#!/bin/bash
# The kernel of aurora-silicon/linux#3534's head (dea5e8b9) with kernel-head-dark-wake.patch (the notes on, T6000's
# wake reason bits, the SMC dark-wake count, the dark wake crumbs in the bytes that outlast a restart, the wake's
# reason kept), as 7.3.0-s2rhd, with the PM core's watchdog for device callbacks on (60 s).
# Source: ./linux (a worktree of ../pr3534-20261130/linux); build tree: ./kbuild, its own.
export PATH="$HOME/.cargo/bin:$HOME/.local/share/sleep-drain/ref-20261126/tools/usr/bin:$PATH"
export RUSTUP_TOOLCHAIN=1.100.0-aarch64-unknown-linux-gnu
P=$HOME/.local/share/sleep-drain/pr3534-20261130
D=$HOME/.local/share/sleep-drain/hd-20261204
R=7.3.0-s2rhd
cd "$D/linux" || exit 1
[[ $(git rev-parse HEAD) == dea5e8b95695eaceb7a0984b47a41e8f4585495b ]] || { echo "the source tree isn't at dea5e8b9"; exit 1; }
git diff --src-prefix=i/ --dst-prefix=w/ HEAD -- | cmp -s - "$D/kernel-head-dark-wake.patch" ||
  { echo "the tree's changes against HEAD aren't kernel-head-dark-wake.patch"; exit 1; }
mkdir -p "$D/kbuild" || exit 1
if [[ ! -e $D/kbuild/.config ]]; then
  cp "$P/kbuild/.config" "$D/kbuild/.config" || exit 1
fi
cp "$D/kbuild/.config" "$D/config-before" || exit 1
scripts/config --file "$D/kbuild/.config" --set-str LOCALVERSION "-s2rhd" || exit 1
# A device callback that hangs in a suspend or resume is a panic after 60 s (and so a record in the PMU) instead of a
# dark screen for good: the hang of 2026-12-04 in the Bluetooth driver's suspend left only its last crumb.
scripts/config --file "$D/kbuild/.config" --enable DPM_WATCHDOG --set-val DPM_WATCHDOG_TIMEOUT 60 || exit 1
make LLVM=1 O=../kbuild LOCALVERSION= olddefconfig > "$D/kconfig.log" 2>&1 || { echo "olddefconfig failed"; exit 1; }
grep -q "^CONFIG_DPM_WATCHDOG=y" "$D/kbuild/.config" && grep -q "^CONFIG_DPM_WATCHDOG_TIMEOUT=60" "$D/kbuild/.config" || { echo "the config did not take the watchdog"; exit 1; }
diff <(grep -v '^#' "$P/kbuild/.config" | sort) <(grep -v '^#' "$D/kbuild/.config" | sort) > "$D/config.diff"
(time nice -n 10 make LLVM=1 O=../kbuild LOCALVERSION= -j8 Image modules dtbs) > "$D/kernel-build.log" 2>&1
rc=$?; echo "kernel build rc=$rc"; ((rc == 0)) || exit $rc
[[ $(cat "$D/kbuild/include/config/kernel.release") == "$R" ]] || { echo "release is $(cat "$D/kbuild/include/config/kernel.release")"; exit 1; }
cd "$D" && rm -rf stage
make -C "$D/linux" LLVM=1 O=../kbuild LOCALVERSION= INSTALL_MOD_PATH="$D/stage/usr" INSTALL_MOD_STRIP=1 modules_install > modinstall.log 2>&1 || { echo "modules_install failed"; exit 1; }
rm -f "stage/usr/lib/modules/$R/build" "stage/usr/lib/modules/$R/source"
cp "$D/kbuild/arch/arm64/boot/Image" "stage/usr/lib/modules/$R/vmlinuz" || exit 1
rm -f "linux-s2rhd-$R.pkg.tar.zst"
tar --zstd -cf "linux-s2rhd-$R.pkg.tar.zst" -C stage "usr/lib/modules/$R" || exit 1
mkdir -p dtbs && cp "$D"/kbuild/arch/arm64/boot/dts/apple/t600[0-2]-*.dtb dtbs/ || exit 1
ls -la "linux-s2rhd-$R.pkg.tar.zst" | awk '{print "package", $5}'
sha256sum "linux-s2rhd-$R.pkg.tar.zst"
for f in dtbs/*.dtb; do cmp -s "$f" "$P/$f" && echo "same as the bundle's: $f" || echo "DIFFERS from the bundle's: $f"; done
echo "build done"
