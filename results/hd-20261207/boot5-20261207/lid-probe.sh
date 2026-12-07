#!/bin/bash
# Awake, as root: does the enclave still answer under a closed lid? No sleep is started. logind's lid handling
# is inhibited while this runs. Every half second it reads 128 bytes of the enclave's random source
# (/dev/hwrng, rng_current apple-sep), with 3 s allowed, and the driver's diagnostics.
#   pkexec bash lid-probe.sh LABEL
# Baseline for 3 s, then it waits 5 minutes for the lid, probes while it is shut (2 minutes at most) and for
# 10 s after it opens.
S=/home/corey/.local/share/sleep-drain/hd-20261207
if [ -z "$LIDPROBE_INHIBITED" ]; then
  exec env LIDPROBE_INHIBITED=1 systemd-inhibit --what=handle-lid-switch --who=sleep-drain \
    --why="enclave probe under a closed lid" --mode=block bash "$0" "$@"
fi
label=$1
log=$S/lid-probe-$label.log
d=/sys/bus/platform/devices/396400000.sep/diag
: > "$log"; chown --reference="$S" "$log"
lid() {
  busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed |
    cut -d' ' -f2
}
probe() {
  local t0 t1 n rc
  t0=$(date +%s%N)
  # pipefail inside the substitution: a read that timed out (124) or failed is the status, not wc's
  n=$(set -o pipefail; timeout 3 dd if=/dev/hwrng bs=128 count=1 status=none 2>/dev/null | wc -c); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) $1 lid=$(lid) hwrng: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) stac=$(cat $d/stac) sleep=$(cat $d/sleep) unhandled=$(cat $d/unhandled_messages) xarm_failures=$(cat $d/xarm_failures)" >> "$log"
  sync "$log"
}
echo "$(date +%T.%3N) start: kernel $(uname -r); rng_current $(cat /sys/class/misc/hw_random/rng_current); ac=$(cat /sys/class/power_supply/macsmc-ac/online)" >> "$log"
for i in 1 2 3 4 5 6; do probe open-before; sleep 0.5; done
i=0
until [ "$(lid)" = true ]; do
  i=$((i + 1))
  if [ $i -gt 3000 ]; then echo "$(date +%T.%3N) no lid close in 5 minutes" >> "$log"; exit 3; fi
  sleep 0.1
done
echo "$(date +%T.%3N) lid closed" >> "$log"
i=0
while [ "$(lid)" = true ] && [ $i -lt 240 ]; do i=$((i + 1)); probe closed; sleep 0.4; done
echo "$(date +%T.%3N) lid closed: $(lid) after $i probes" >> "$log"
for i in $(seq 1 20); do probe after; sleep 0.5; done
# Not while the lid is still shut: logind would suspend at once.
i=0
while [ "$(lid)" = true ] && [ $i -lt 6000 ]; do i=$((i + 1)); sleep 0.1; done
echo "$(date +%T.%3N) end, lid closed: $(lid)" >> "$log"
