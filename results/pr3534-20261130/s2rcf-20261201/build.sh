#!/bin/bash
# The kernel of olivergreg/linux test/t6000-s2r-commit-fixes (c02b26ef) with the local notes-on patch, as 7.3.0-s2rcf.
# Source and build tree are the PR's (../pr3534-20261130/linux, kbuild), reused; everything made lands here.
export PATH="$HOME/.cargo/bin:$HOME/.local/share/sleep-drain/ref-20261126/tools/usr/bin:$PATH"
P=$HOME/.local/share/sleep-drain/pr3534-20261130
D=$HOME/.local/share/sleep-drain/cf-20261130
R=7.3.0-s2rcf
cd "$P/linux" || exit 1
# The source tree is reused and was prepared by hand before the build of 2026-11-30 (git checkout --detach of
# c02b26ef, then the three edits of kernel-notes-on-cf.patch). These two checks were added after that build, so that
# a rerun can't make a package of this name from another commit or without the patch; that build's own source was
# confirmed afterwards (HEAD, git status, and the branch's own strings in sleep.o and the image).
[[ $(git rev-parse HEAD) == c02b26ef258146f91e40b8c87a6146c9b9dd1b63 ]] || { echo "the source tree isn't at c02b26ef"; exit 1; }
# Against HEAD, not the index: a staged change is compiled too. The prefixes are the archived patch's.
git diff --src-prefix=i/ --dst-prefix=w/ HEAD -- | cmp -s - "$D/kernel-notes-on-cf.patch" ||
  { echo "the tree's changes against HEAD aren't kernel-notes-on-cf.patch"; exit 1; }
cp "$P/kbuild/.config" "$D/config-before" || exit 1
scripts/config --file "$P/kbuild/.config" --set-str LOCALVERSION "-s2rcf" || exit 1
make LLVM=1 O=../kbuild LOCALVERSION= olddefconfig > "$D/kconfig.log" 2>&1 || { echo "olddefconfig failed"; exit 1; }
diff <(grep -v '^#' "$D/config-before" | sort) <(grep -v '^#' "$P/kbuild/.config" | sort) > "$D/config.diff"
(time nice -n 5 make LLVM=1 O=../kbuild LOCALVERSION= -j8 Image modules dtbs) > "$D/kernel-build.log" 2>&1
rc=$?; echo "kernel build rc=$rc"; ((rc == 0)) || exit $rc
[[ $(cat "$P/kbuild/include/config/kernel.release") == "$R" ]] || { echo "release is $(cat "$P/kbuild/include/config/kernel.release")"; exit 1; }
cd "$D" && rm -rf stage
make -C "$P/linux" LLVM=1 O=../kbuild LOCALVERSION= INSTALL_MOD_PATH="$D/stage/usr" INSTALL_MOD_STRIP=1 modules_install > modinstall.log 2>&1 || { echo "modules_install failed"; exit 1; }
rm -f "stage/usr/lib/modules/$R/build" "stage/usr/lib/modules/$R/source"
cp "$P/kbuild/arch/arm64/boot/Image" "stage/usr/lib/modules/$R/vmlinuz" || exit 1
rm -f "linux-s2rcf-$R.pkg.tar.zst"
tar --zstd -cf "linux-s2rcf-$R.pkg.tar.zst" -C stage "usr/lib/modules/$R" || exit 1
mkdir -p dtbs && cp "$P"/kbuild/arch/arm64/boot/dts/apple/t600[0-2]-*.dtb dtbs/ || exit 1
ls -la "linux-s2rcf-$R.pkg.tar.zst" | awk '{print "package", $5}'
for f in dtbs/*.dtb; do cmp -s "$f" "$P/$f" && echo "same as the PR's: $f" || echo "DIFFERS from the PR's: $f"; done
echo "build done"
