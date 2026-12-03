#!/bin/bash
# drain.sh [PERCENT]   run the battery down to PERCENT (default 15) with all cores busy, as the user
# 2026-12-03: to have the battery where it was at the hang of 12-01 (14%). Stops at the level, on the charger,
# or when ~/drain-stop exists. Holds an idle inhibitor for its whole run, so the session doesn't lock or sleep
# meanwhile: it starts itself again under systemd-inhibit. (On 12-03 the inhibitor was on the command line
# instead: systemd-inhibit --what=idle --who=battery-drain --why="..." drain.sh 15.)
set -u
if [[ -z ${DRAIN_INHIBITED:-} ]]; then
  DRAIN_INHIBITED=1 exec systemd-inhibit --what=idle --who=battery-drain \
    --why="running the battery down for a sleep test" "$0" "$@"
fi
to=${1:-15}
D=$(dirname "$(readlink -f "$0")")
B=/sys/class/power_supply/macsmc-battery
say() { echo "$(date -Is) $*" | tee -a "$D/drain.log"; }
pids=()
trap 'kill "${pids[@]}" 2>/dev/null' EXIT
for _ in $(seq "$(nproc)"); do yes > /dev/null & pids+=($!); done
say "draining from $(cat $B/capacity)% to $to%, $(nproc) cores busy"
while :; do
  cap=$(cat $B/capacity); st=$(cat $B/status)
  [[ -e $HOME/drain-stop ]] && { say "stop file: ending at $cap%"; break; }
  [[ $st == Discharging ]] || { say "battery status $st: ending at $cap%"; break; }
  ((cap > to)) || { say "reached $cap%"; break; }
  /usr/bin/sleep 20
done
kill "${pids[@]}" 2>/dev/null
notify-send -u critical "Battery drain finished" "At $(cat $B/capacity)%. The lid-and-charger run is next." 2>/dev/null
say "done: $(cat $B/capacity)%"
