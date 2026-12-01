#!/bin/bash
# overnight.sh END_EPOCH   deep sleeps of up to an hour each, one after the other, until END_EPOCH (as the user)
#
# The night of 2026-11-30 on the PR's kernel (7.3.0-s2rpr), on battery, lid open. Each sleep is the reviewed helper's
# "go" (the PMU RTC's alarm, then mem written directly: no systemd hook runs, so neither the nights' power-off nor the
# radios flag applies). The gauge is read right before and right after each, and one line per sleep goes to night.tsv.
# It stops at END_EPOCH, at the first sleep that isn't a shown wake, below 12% battery, on the charger, or when
# ~/overnight-stop exists. A sleep that ends more than 10 s before its alarm is logged as an early wake; the next one
# then waits three minutes (time to touch ~/overnight-stop), and in the last hour and a half an early wake ends the night.
set -u
end=${1:?END_EPOCH}
D=$(dirname "$(readlink -f "$0")")
B=/sys/class/power_supply/macsmc-battery
H=/usr/local/lib/sleep-drain/sleep-test
L=$D/night.log
T=$D/night.tsv
say() { echo "$(date -Is) $*" >> "$L"; }
rd() { echo "$(cat $B/energy_now) $(cat $B/charge_now) $(cat $B/capacity) $(cat $B/status)"; }
[[ -f $T ]] || printf 'start\tend\tasked_s\tslept_s\tenergy_before_uWh\tenergy_after_uWh\tcharge_before_uAh\tcharge_after_uAh\tresult\n' > "$T"
say "night starts: kernel $(uname -r), until $(date -d "@$end" -Is), battery: $(rd)"
n=0
while :; do
  now=$(date +%s)
  left=$((end - now))
  ((left >= 30)) || { say "end time reached after $n sleeps"; break; }
  [[ ! -e $HOME/overnight-stop ]] || { say "stop file found after $n sleeps"; break; }
  read -r e0 c0 cap st <<< "$(rd)"
  ((cap >= 12)) || { say "battery at $cap%: stopping after $n sleeps"; break; }
  [[ $st == Discharging ]] || { say "battery status is $st, not Discharging: stopping after $n sleeps"; break; }
  secs=$((left < 3540 ? left : 3540))  # this PMU clock's driver takes an alarm at most 3600 s ahead
  t0=$(date -Is)
  out=$(pkexec "$H" go "$secs" 2>&1)
  rc=$?
  read -r e1 c1 cap1 st1 <<< "$(rd)"
  t1=$(date -Is)
  line=$(grep -E 'WOKE|NOT a wake|REFUSED' <<< "$out" | tail -n 1)
  slept=$(sed -n 's/.*WOKE after \([0-9]*\) s.*/\1/p' <<< "$line")
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$t0" "$t1" "$secs" "${slept:--}" "$e0" "$e1" "$c0" "$c1" "rc=$rc ${line:-$(tail -n 1 <<< "$out")}" >> "$T"
  sync
  n=$((n + 1))
  if ((rc != 0)); then say "sleep $n: the helper returned $rc: stopping. $out"; break; fi
  if [[ -n $slept ]] && ((slept < secs - 10)); then
    say "sleep $n: EARLY wake after $slept s of $secs: $line"
    if (($(date +%s) >= end - 5400)); then say "in the night's last hour and a half: taken as somebody at the Mac; stopping"; break; fi
    notify-send -u critical -t 170000 "Overnight sleep test" "Going back to sleep in 3 minutes. To stop it: touch ~/overnight-stop" 2> /dev/null
    sleep 180
  else
    sleep 10
  fi
done
say "night ends: $n sleeps, battery: $(rd)"
notify-send -u critical "Overnight sleep test" "Finished: $n sleeps. The Mac stays awake now." 2> /dev/null
