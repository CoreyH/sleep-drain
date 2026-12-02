#!/bin/bash
# guard-path.sh   the lid close of 2026-12-01 13:00 again, as the user: the lid's suspend held back for 32 s, then asked for
#
# That day sleep-guard (battery at 14%) held logind's lid handling, waited 30 s with the lid shut, was refused its
# power-off and suspended instead: the panel had been powered off ("dcp_poweroff() done") 27 s before the sleep began.
# This holds the same inhibitor, waits for the lid to close, waits 32 s, releases it and asks for the suspend.
set -u
L=$(dirname "$(readlink -f "$0")")/guard-path.log
say() { echo "$(date -Is) $*" | tee -a "$L"; }
lid() { busctl --system get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed 2>/dev/null | awk '{print $2}'; }
systemd-inhibit --what=handle-lid-switch --who=guard-path-test --mode=block --why="test: the lid's suspend held back 32 s" sleep 900 &
inh=$!
trap 'kill $inh 2>/dev/null' EXIT
sleep 1
say "inhibitor held (pid $inh), kernel $(uname -r), battery $(cat /sys/class/power_supply/macsmc-battery/status) $(cat /sys/class/power_supply/macsmc-battery/capacity)%, waiting up to 10 min for the lid"
n=0
until [[ $(lid) == true ]]; do sleep 1; n=$((n + 1)); ((n < 600)) || { say "no lid close in 10 minutes: giving up"; exit 1; }; done
say "lid closed; ac online: $(cat /sys/class/power_supply/macsmc-ac/online)"
sleep 32
if [[ $(lid) != true ]]; then say "lid open again: no suspend"; exit 1; fi
say "32 s on: releasing the inhibitor and suspending; ac online: $(cat /sys/class/power_supply/macsmc-ac/online)"
kill $inh 2>/dev/null; wait $inh 2>/dev/null
sync
systemctl suspend
rc=$?  # recorded since the run of 16:43 (Pullfrog on #149): a refused request shows
sleep 20
say "after the suspend call (status $rc): awake"
exit "$rc"
