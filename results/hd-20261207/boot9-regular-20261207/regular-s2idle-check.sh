#!/bin/bash
# As root, on the regular kernel (s2idle): does the enclave still answer after one ordinary sleep? Reads of 128
# bytes from /dev/hwrng before and after a 15 s s2idle sleep that rtcwake starts itself (no systemd, no hooks),
# and the mailbox's two status words after it. Standard output only. Then the installer, if asked (--install).
d=/sys/bus/platform/devices/396400000.sep/diag
peek=/home/corey/.local/share/sleep-drain/hd-20261207/sep-mbox-peek
probe() {
  local t0 t1 n rc
  t0=$(date +%s%N)
  n=$(set -o pipefail; timeout 3 dd if=/dev/hwrng bs=128 count=1 status=none 2>/dev/null | wc -c); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) $1 hwrng: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) sleep=$(cat $d/sleep) sleeps=$(cat $d/sleeps)"
}
start=$(date +%s)
echo "$(date +%T.%3N) start: kernel $(uname -r); mem_sleep $(cat /sys/power/mem_sleep); rng_current $(cat /sys/class/misc/hw_random/rng_current); ac=$(cat /sys/class/power_supply/macsmc-ac/online) battery=$(cat /sys/class/power_supply/macsmc-battery/capacity)%"
for i in 1 2 3; do probe before; sleep 0.5; done
[ -x $peek ] && $peek 1
sync
rtcwake -d rtc1 -m freeze -s 15 2>&1 | tail -2; echo "$(date +%T.%3N) rtcwake returned ${PIPESTATUS[0]}"
for i in 1 2 3 4 5 6 7 8; do probe after; sleep 0.5; done
[ -x $peek ] && $peek 1
echo "== the kernel's lines since the start"
journalctl -b -k -o short-monotonic --no-hostname --since "@$((start - 1))" 2>/dev/null |
  grep -E "apple_sep|apple-sleep|PM: |hwrng|dcp_power" | cut -c1-200
if [ "$1" = --install ]; then
  echo "== the installer"
  bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd 2>&1 | tail -14; echo "installer exit ${PIPESTATUS[0]}"
fi
