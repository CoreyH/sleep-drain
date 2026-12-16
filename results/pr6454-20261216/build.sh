#!/bin/bash
# aurora-silicon/linux#6454 at its head be6a2431 (2026-12-15: main with ".require_enclave = true" on the T6000 sleep
# profile), with NO local change, for that pull request's hardware row on this Mac. As 7.3.0-s2r6454. The config
# starts from mn-20261208's (s2rhd's of 12-07: the PM core's 60 s watchdog for device callbacks included, a config
# choice, not a source change), through olddefconfig: what main added since 12-08 takes its default.
# Source: ./linux (a worktree of ../pr3534-20261130/linux); build tree: ./kbuild, its own.
export PATH="$HOME/.cargo/bin:$HOME/.local/share/sleep-drain/ref-20261126/tools/usr/bin:$PATH"
export RUSTUP_TOOLCHAIN=1.100.0-aarch64-unknown-linux-gnu
P=$HOME/.local/share/sleep-drain/mn-20261208
D=$HOME/.local/share/sleep-drain/pr6454-20261216
R=7.3.0-s2r6454
cd "$D/linux" || exit 1
[[ $(git rev-parse HEAD) == be6a2431c6809e16c46307de696e007f39b0a855 ]] || { echo "the source tree isn't at be6a2431"; exit 1; }
[[ -z $(git status --porcelain --untracked-files=no) ]] || { echo "the tree has local changes"; exit 1; }
mkdir -p "$D/kbuild" || exit 1
if [[ ! -e $D/kbuild/.config ]]; then
  cp "$P/kbuild/.config" "$D/kbuild/.config" || exit 1
fi
cp "$D/kbuild/.config" "$D/config-before" || exit 1
scripts/config --file "$D/kbuild/.config" --set-str LOCALVERSION "-s2r6454" || exit 1
scripts/config --file "$D/kbuild/.config" --enable DPM_WATCHDOG --set-val DPM_WATCHDOG_TIMEOUT 60 || exit 1
make LLVM=1 O=../kbuild LOCALVERSION= olddefconfig > "$D/kconfig.log" 2>&1 || { echo "olddefconfig failed"; exit 1; }
diff <(grep -v '^#' "$P/kbuild/.config" | sort) <(grep -v '^#' "$D/kbuild/.config" | sort) > "$D/config.diff"
# Against s2rmn's config: the name differs, and whatever main's Kconfig added, dropped or changed since 12-08, which
# config.diff lists for the record (olddefconfig's answers, none of them chosen here).
grep -q '^> CONFIG_LOCALVERSION="-s2r6454"' "$D/config.diff" || { echo "the config's name isn't -s2r6454: nothing built"; exit 1; }
for want in CONFIG_APPLE_SOC_SLEEP=y CONFIG_DPM_WATCHDOG=y CONFIG_DPM_WATCHDOG_TIMEOUT=60 CONFIG_RTC_DRV_APPLE_PMU CONFIG_APPLE_SEP; do
  grep -q "^$want" "$D/kbuild/.config" || { echo "the config lacks $want: nothing built"; exit 1; }
done
echo "config: $(grep -c '^[<>]' "$D/config.diff") lines differ from s2rmn's (config.diff)"
(time nice -n 19 ionice -c 3 make LLVM=1 O=../kbuild LOCALVERSION= -j${JOBS:-4} Image modules dtbs) > "$D/kernel-build.log" 2>&1
rc=$?; echo "kernel build rc=$rc"; ((rc == 0)) || exit $rc
[[ $(cat "$D/kbuild/include/config/kernel.release") == "$R" ]] || { echo "release is $(cat "$D/kbuild/include/config/kernel.release")"; exit 1; }
cd "$D" && rm -rf stage
make -C "$D/linux" LLVM=1 O=../kbuild LOCALVERSION= INSTALL_MOD_PATH="$D/stage/usr" INSTALL_MOD_STRIP=1 modules_install > modinstall.log 2>&1 || { echo "modules_install failed"; exit 1; }
rm -f "stage/usr/lib/modules/$R/build" "stage/usr/lib/modules/$R/source"
cp "$D/kbuild/arch/arm64/boot/Image" "stage/usr/lib/modules/$R/vmlinuz" || exit 1
rm -f "linux-s2r6454-$R.pkg.tar.zst"
tar --zstd -cf "linux-s2r6454-$R.pkg.tar.zst" -C stage "usr/lib/modules/$R" || exit 1
mkdir -p dtbs && cp "$D"/kbuild/arch/arm64/boot/dts/apple/t600[0-2]-*.dtb dtbs/ || exit 1
ls -la "linux-s2r6454-$R.pkg.tar.zst" | awk '{print "package", $5}'
sha256sum "linux-s2r6454-$R.pkg.tar.zst"
for f in dtbs/*.dtb; do cmp -s "$f" "$P/$f" && echo "same as feebf517's: $f" || echo "DIFFERS from feebf517's: $f"; done
echo "build done"
