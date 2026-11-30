#!/bin/bash
# As root, one prompt.
# 1. A drop-in for linux-modules-cleanup.service (kernel-modules-hook): at every boot that service moves away the
#    module tree of any kernel pacman doesn't own, which is what removed the test kernels' modules between runs on
#    11-27 and 11-30. The drop-in makes it also skip the releases test-kernel has installed
#    (/var/lib/sleep-drain/test-kernels/*, first line). Undo: delete the file and daemon-reload.
# 2. Both test kernels removed; the PR's kernel installed afresh (masked safe entry only) and selected.
# 3. The second stage swapped for the unmodified aura bundle (the stock kept).
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
T=/usr/local/bin/test-kernel
{
  mkdir -p /etc/systemd/system/linux-modules-cleanup.service.d
  cat > /etc/systemd/system/linux-modules-cleanup.service.d/sleep-drain-test-kernels.conf <<'UNIT'
# Written for sleep-drain's test-kernel (2026-11-30): leave the module trees of installed test kernels alone.
[Service]
ExecStart=
ExecStart=/bin/bash -exc 'for i in /usr/lib/modules/[0-9]*; do if [[ $${i##*/} = \'%v\' ]] || pacman -Qo "$${i}" || grep -q -x -F -- "$${i##*/}" /var/lib/sleep-drain/test-kernels/* 2>/dev/null; then continue; fi; rsync -AHXal "$${i}" /usr/lib/modules/.old/; rm -rf "$${i}"; done'
UNIT
  systemctl daemon-reload; echo "drop-in written: $(systemctl show -p ExecStart --value linux-modules-cleanup.service | grep -c test-kernels) ExecStart line(s) with the skip"
  for n in s2rref s2rpr; do echo "\$ test-kernel remove $n"; "$T" remove "$n"; echo "rc=$?"; done
  echo "\$ test-kernel install --safe-masked-only s2rpr"; "$T" install --safe-masked-only "$D/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst" s2rpr; rc=$?; echo "rc=$rc"
  if ((rc == 0)); then echo "\$ test-kernel boot s2rpr --safe-masked"; "$T" boot s2rpr --safe-masked; rc=$?; echo "rc=$rc"; fi
  if ((rc == 0)); then
    /usr/local/bin/ref-loader install --recovery-checked "$D/boot.bin.aura" > /tmp/rl.$$ 2>&1; rc=$?
    grep -E '^(installed|ref-loader:)' /tmp/rl.$$; rm -f /tmp/rl.$$; echo "rc=$rc"
    ((rc == 0)) || { /usr/local/bin/ref-loader verify-recipe > /dev/null 2>&1 && "$T" unselect; }
  fi
  ls /usr/lib/modules/
} > "$D/protect-and-setup-pr.out" 2>&1
chown corey:corey "$D/protect-and-setup-pr.out"
