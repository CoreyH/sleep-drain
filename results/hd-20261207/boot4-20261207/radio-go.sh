#!/bin/bash
# One timed deep sleep (sleep-test go 30) with WiFi and Bluetooth soft-blocked OFFSET seconds after the helper
# is started, as sleep-drain-log's radios-off does a few ms before a lid's suspend. Unblocks after the wake.
#   radio-go.sh OFFSET LABEL
# Prints the times (ms of the day's seconds) and, from the journal, when the helper wrote mem and when the
# kernel's suspend began, so that the gap between the block and the suspend is a reading, not a guess.
S=$HOME/.local/share/sleep-drain/hd-20261207
off=$1; label=$2
out=$S/go30-boot4-radio-$label.out
trap 'rfkill unblock wlan bluetooth' EXIT
now() { date +%s%N; }
t0=$(now)
pkexec /usr/local/lib/sleep-drain/sleep-test go 30 > "$out" 2>&1 &
pid=$!
sleep "$off"
t1=$(now)
rfkill block wlan bluetooth; brc=$?
t2=$(now)
wait $pid; rc=$?
t3=$(now)
rfkill unblock wlan bluetooth
trap - EXIT
since=$(date -d "@$((t0 / 1000000000 - 2))" +%T)
j=$(journalctl -b -o short-unix --no-hostname --since "$since" 2>/dev/null)
w=$(echo "$j" | grep -E "sleep-test [0-9-]+: writing mem" | tail -1 | cut -d' ' -f1)
e=$(echo "$j" | grep "PM: suspend entry" | tail -1 | cut -d' ' -f1)
dbg=$(echo "$j" | grep -E "local debug: (sleep request|the enclave)" | tail -1 | sed 's/.*local debug: //')
awk -v t0="$t0" -v t1="$t1" -v t2="$t2" -v t3="$t3" -v w="$w" -v e="$e" -v off="$off" -v label="$label" -v rc="$rc" 'BEGIN {
  s0 = t0 / 1e9
  printf "%s offset=%s rc=%s block: started +%.0f ms, done +%.0f ms (took %.0f); writing mem +%.0f ms; suspend entry +%.0f ms; block done to suspend entry: %.0f ms; back after %.1f s\n",
    label, off, rc, (t1/1e9 - s0) * 1000, (t2/1e9 - s0) * 1000, (t2 - t1) / 1e6, (w - s0) * 1000, (e - s0) * 1000, (e - t2/1e9) * 1000, (t3 - t0) / 1e9 }'
sed -n 2p "$out" | cut -c1-110
echo "  $dbg"
# Added after boot 4's thirteen runs, whose block status wasn't recorded (timing-boot4-radio.txt).
echo "  rfkill block status: $brc"
exit $rc
