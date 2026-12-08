#!/bin/bash
# aurora-silicon/linux main at feebf517 (2026-12-08; it has #3534's merge 1c3d01e8, the gpio fix 982105862 in it),
# with NO local change: what will ship, for this Mac. As 7.3.0-s2rmn. The config starts from hd-20261207's (the
# PM core's 60 s watchdog for device callbacks included: a config choice, not a source change).
# Source: ./linux (a worktree of ../pr3534-20261130/linux); build tree: ./kbuild, its own.
export PATH="$HOME/.cargo/bin:$HOME/.local/share/sleep-drain/ref-20261126/tools/usr/bin:$PATH"
export RUSTUP_TOOLCHAIN=1.100.0-aarch64-unknown-linux-gnu
P=$HOME/.local/share/sleep-drain/hd-20261207
D=$HOME/.local/share/sleep-drain/mn-20261208
R=7.3.0-s2rmn
cd "$D/linux" || exit 1
[[ $(git rev-parse HEAD) == feebf517706c2f4a949c0e721aebc96719799718 ]] || { echo "the source tree isn't at feebf517"; exit 1; }
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo "the tree has local changes"; exit 1; }
mkdir -p "$D/kbuild" || exit 1
if [[ ! -e $D/kbuild/.config ]]; then
  cp "$P/kbuild/.config" "$D/kbuild/.config" || exit 1
fi
cp "$D/kbuild/.config" "$D/config-before" || exit 1
scripts/config --file "$D/kbuild/.config" --set-str LOCALVERSION "-s2rmn" || exit 1
scripts/config --file "$D/kbuild/.config" --enable DPM_WATCHDOG --set-val DPM_WATCHDOG_TIMEOUT 60 || exit 1
make LLVM=1 O=../kbuild LOCALVERSION= olddefconfig > "$D/kconfig.log" 2>&1 || { echo "olddefconfig failed"; exit 1; }
diff <(grep -v '^#' "$P/kbuild/.config" | sort) <(grep -v '^#' "$D/kbuild/.config" | sort) > "$D/config.diff"
# One line may differ from s2rhd's config, the name: a config left over from an experiment is no build of this name.
[[ $(grep -c '^[<>]' "$D/config.diff") == 2 && $(grep -c '^[<>] CONFIG_LOCALVERSION=' "$D/config.diff") == 2 ]] ||
  { echo "the config differs from s2rhd's in more than CONFIG_LOCALVERSION (config.diff): nothing built"; exit 1; }
(time nice -n 10 make LLVM=1 O=../kbuild LOCALVERSION= -j8 Image modules dtbs) > "$D/kernel-build.log" 2>&1
rc=$?; echo "kernel build rc=$rc"; ((rc == 0)) || exit $rc
[[ $(cat "$D/kbuild/include/config/kernel.release") == "$R" ]] || { echo "release is $(cat "$D/kbuild/include/config/kernel.release")"; exit 1; }
cd "$D" && rm -rf stage
make -C "$D/linux" LLVM=1 O=../kbuild LOCALVERSION= INSTALL_MOD_PATH="$D/stage/usr" INSTALL_MOD_STRIP=1 modules_install > modinstall.log 2>&1 || { echo "modules_install failed"; exit 1; }
rm -f "stage/usr/lib/modules/$R/build" "stage/usr/lib/modules/$R/source"
cp "$D/kbuild/arch/arm64/boot/Image" "stage/usr/lib/modules/$R/vmlinuz" || exit 1
rm -f "linux-s2rmn-$R.pkg.tar.zst"
tar --zstd -cf "linux-s2rmn-$R.pkg.tar.zst" -C stage "usr/lib/modules/$R" || exit 1
mkdir -p dtbs && cp "$D"/kbuild/arch/arm64/boot/dts/apple/t600[0-2]-*.dtb dtbs/ || exit 1
ls -la "linux-s2rmn-$R.pkg.tar.zst" | awk '{print "package", $5}'
sha256sum "linux-s2rmn-$R.pkg.tar.zst"
for f in dtbs/*.dtb; do cmp -s "$f" "$P/$f" && echo "same as 784a855d's: $f" || echo "DIFFERS from 784a855d's: $f"; done
echo "build done"
