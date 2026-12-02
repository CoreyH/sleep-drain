#!/bin/bash
# series.sh SECONDS...   deep sleeps by the alarm, one after the other, on the running experimental kernel (as the user)
#
# 2026-12-02, the author's test branch (7.3.0-s2rcf), on battery, lid open, nobody at the keyboard. Each sleep is the
# helper's "go" (the PMU RTC's alarm, mem written directly, no systemd hook). The gauge is read right before, right
# after and 15 s after each (the first reading after a wake is stale), and the PMU's step notes after each. One line
# per sleep goes to series.tsv. It stops at the first sleep that isn't a shown wake, below 12% battery, off battery,
# or when ~/series-stop exists. An early wake is logged and the series goes on.
set -u
D=$(dirname "$(readlink -f "$0")")
B=/sys/class/power_supply/macsmc-battery
H=/usr/local/lib/sleep-drain/sleep-test
L=$D/series.log
T=$D/series.tsv
say() { echo "$(date -Is) $*" >> "$L"; }
rd() { echo "$(cat $B/energy_now) $(cat $B/charge_now) $(cat $B/capacity) $(cat $B/status)"; }
[[ -f $T ]] || printf 'start\tend\tasked_s\tslept_s\tenergy_before_uWh\tenergy_after_uWh\tenergy_15s_after_uWh\tnotes\tresult\n' > "$T"
say "series starts: kernel $(uname -r), sleeps: $*, battery: $(rd)"
n=0
for secs in "$@"; do
  [[ ! -e $HOME/series-stop ]] || { say "stop file found after $n sleeps"; break; }
  read -r e0 c0 cap st <<< "$(rd)"
  ((cap >= 12)) || { say "battery at $cap%: stopping after $n sleeps"; break; }
  [[ $st == Discharging ]] || { say "battery status is $st, not Discharging: stopping after $n sleeps"; break; }
  t0=$(date -Is)
  out=$(pkexec "$H" go "$secs" 2>&1)
  rc=$?
  read -r e1 c1 cap1 st1 <<< "$(rd)"
  t1=$(date -Is)
  n=$((n + 1))
  printf '%s\n' "--- sleep $n ($secs s) rc=$rc" "$out" >> "$D/go-output.log"
  line=$(grep -E 'WOKE|NOT a wake|REFUSED' <<< "$out" | tail -n 1)
  slept=$(sed -n 's/.*WOKE after \([0-9]*\) s.*/\1/p' <<< "$line")
  sleep 15
  read -r e2 _ <<< "$(rd)"
  notes=$(pkexec "$H" notes 2>&1 | sed -n 's/^0x8308: \([0-9a-f ]*[0-9a-f]\).*/\1/p')
  printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$t0" "$t1" "$secs" "${slept:--}" "$e0" "$e1" "$e2" "$notes" "rc=$rc ${line:-$(tail -n 1 <<< "$out")}" >> "$T"
  sync
  if ((rc != 0)); then say "sleep $n: the helper returned $rc: stopping. $out"; break; fi
  if [[ -n $slept ]] && ((slept < secs - 10)); then say "sleep $n: EARLY wake after $slept s of $secs: $line"; fi
  sleep 10
done
say "series ends: $n sleeps, battery: $(rd)"
