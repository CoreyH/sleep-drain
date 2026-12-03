#!/bin/bash
# The kernel of olivergreg/linux test/t6000-s2r-commit-fixes (c02b26ef) with kernel-dark-wake.patch (the notes-on patch, the SMC dark-wake count, the dark wake crumbs), as 7.3.0-s2rdw.
# Source and build tree are the PR's (../pr3534-20261130/linux, kbuild), reused; everything made lands here.
export PATH="$HOME/.cargo/bin:$HOME/.local/share/sleep-drain/ref-20261126/tools/usr/bin:$PATH"
# The toolchain the build tree was configured with (the system update of 2026-12-03 made 1.100.1 the default, without
# its library source, and the kernel's prepare step stops there).
export RUSTUP_TOOLCHAIN=1.100.0-aarch64-unknown-linux-gnu
P=$HOME/.local/share/sleep-drain/pr3534-20261130
D=$HOME/.local/share/sleep-drain/dw-20261203
R=7.3.0-s2rdw
cd "$P/linux" || exit 1
# The source tree is reused (git checkout --detach of c02b26ef, edited in place). These two checks keep a rerun
# from making a package of this name from another commit or from other edits than the archived patch.
[[ $(git rev-parse HEAD) == c02b26ef258146f91e40b8c87a6146c9b9dd1b63 ]] || { echo "the source tree isn't at c02b26ef"; exit 1; }
# Against HEAD, not the index: a staged change is compiled too. The prefixes are the archived patch's.
git diff --src-prefix=i/ --dst-prefix=w/ HEAD -- | cmp -s - "$D/kernel-dark-wake.patch" ||
  { echo "the tree's changes against HEAD aren't kernel-dark-wake.patch"; exit 1; }
cp "$P/kbuild/.config" "$D/config-before" || exit 1
scripts/config --file "$P/kbuild/.config" --set-str LOCALVERSION "-s2rdw" || exit 1
make LLVM=1 O=../kbuild LOCALVERSION= olddefconfig > "$D/kconfig.log" 2>&1 || { echo "olddefconfig failed"; exit 1; }
diff <(grep -v '^#' "$D/config-before" | sort) <(grep -v '^#' "$P/kbuild/.config" | sort) > "$D/config.diff"
(time nice -n 5 make LLVM=1 O=../kbuild LOCALVERSION= -j8 Image modules dtbs) > "$D/kernel-build.log" 2>&1
rc=$?; echo "kernel build rc=$rc"; ((rc == 0)) || exit $rc
[[ $(cat "$P/kbuild/include/config/kernel.release") == "$R" ]] || { echo "release is $(cat "$P/kbuild/include/config/kernel.release")"; exit 1; }
cd "$D" && rm -rf stage
make -C "$P/linux" LLVM=1 O=../kbuild LOCALVERSION= INSTALL_MOD_PATH="$D/stage/usr" INSTALL_MOD_STRIP=1 modules_install > modinstall.log 2>&1 || { echo "modules_install failed"; exit 1; }
rm -f "stage/usr/lib/modules/$R/build" "stage/usr/lib/modules/$R/source"
cp "$P/kbuild/arch/arm64/boot/Image" "stage/usr/lib/modules/$R/vmlinuz" || exit 1
rm -f "linux-s2rdw-$R.pkg.tar.zst"
tar --zstd -cf "linux-s2rdw-$R.pkg.tar.zst" -C stage "usr/lib/modules/$R" || exit 1
mkdir -p dtbs && cp "$P"/kbuild/arch/arm64/boot/dts/apple/t600[0-2]-*.dtb dtbs/ || exit 1
ls -la "linux-s2rdw-$R.pkg.tar.zst" | awk '{print "package", $5}'
for f in dtbs/*.dtb; do cmp -s "$f" "$P/$f" && echo "same as the PR's: $f" || echo "DIFFERS from the PR's: $f"; done
echo "build done"
