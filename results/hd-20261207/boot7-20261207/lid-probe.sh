#!/bin/bash
# Awake, as root: does the enclave still answer under a closed lid? No sleep is started. logind's lid handling
# is inhibited while this runs. Every half second it reads 128 bytes of the enclave's random source
# (/dev/hwrng, rng_current apple-sep), with 3 s allowed, and the driver's diagnostics.
#   pkexec bash lid-probe.sh > lid-probe-LABEL.log
# It writes to its standard output and to nothing else: the caller's shell makes the log. (As run in boot 7 it
# took a LABEL and made the log itself, as root, in the user's directory; changed after #176's review.)
# Baseline for 3 s, then it waits 5 minutes for the lid, probes while it is shut (dense, quiet, dense: below)
# and for 10 s after it opens.
if [ -z "$LIDPROBE_INHIBITED" ]; then
  exec env LIDPROBE_INHIBITED=1 systemd-inhibit --what=handle-lid-switch --who=sleep-drain \
    --why="enclave probe under a closed lid" --mode=block bash "$0" "$@"
fi
d=/sys/bus/platform/devices/396400000.sep/diag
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
  echo "$(date +%T.%3N) $1 lid=$(lid) hwrng: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) stac=$(cat $d/stac) sleep=$(cat $d/sleep) unhandled=$(cat $d/unhandled_messages) xarm_failures=$(cat $d/xarm_failures)"
}
echo "$(date +%T.%3N) start: kernel $(uname -r); rng_current $(cat /sys/class/misc/hw_random/rng_current); ac=$(cat /sys/class/power_supply/macsmc-ac/online)"
for i in 1 2 3 4 5 6; do probe open-before; sleep 0.5; done
i=0
until [ "$(lid)" = true ]; do
  i=$((i + 1))
  if [ $i -gt 3000 ]; then echo "$(date +%T.%3N) no lid close in 5 minutes"; exit 3; fi
  sleep 0.1
done
echo "$(date +%T.%3N) lid closed"
# Dense for 15 s, then 45 s with no read of ours (the failing sleeps had none in the 38 s before their request;
# the kernel's own entropy thread still asks when it likes), then dense again until the lid opens (150 s at most).
i=0; t0=$(date +%s); q=0
while [ "$(lid)" = true ]; do
  e=$(($(date +%s) - t0))
  [ $e -ge 150 ] && break
  if [ $e -lt 15 ] || [ $e -ge 60 ]; then
    i=$((i + 1)); probe closed; sleep 0.4
  else
    [ $q = 0 ] && { echo "$(date +%T.%3N) quiet: no read from here until 60 s after the close"; q=1; }
    sleep 0.2
  fi
done
echo "$(date +%T.%3N) lid closed: $(lid) after $i probes"
for i in $(seq 1 20); do probe after; sleep 0.5; done
# Not while the lid is still shut: logind would suspend at once.
i=0
while [ "$(lid)" = true ] && [ $i -lt 6000 ]; do i=$((i + 1)); sleep 0.1; done
echo "$(date +%T.%3N) end, lid closed: $(lid)"
