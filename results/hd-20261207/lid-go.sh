#!/bin/bash
# Timed deep sleeps (sleep-test go 30) under a closed lid, with logind's lid handling inhibited: the lid's
# physical state without logind's suspend, the sleep hooks or the lock screen.
#   lid-go.sh LABEL DELAY [DELAY...]
# One sleep per DELAY. The first DELAY counts from the lid's close (logind's own suspend starts about 1.5 s
# after it), each later one from the wake before it. Waits 10 minutes for the close, stops if the lid is
# open when a sleep is due, and holds the inhibitor until the lid opens again, so that logind doesn't
# suspend a Mac whose lid is still shut when the runs are over.
# LIDGO_DRY=1: no wait for the lid and no sleep, to check the script itself.
S=$HOME/.local/share/sleep-drain/hd-20261207
if [ -z "$LIDGO_INHIBITED" ]; then
  exec env LIDGO_INHIBITED=1 systemd-inhibit --what=handle-lid-switch --who=sleep-drain \
    --why="timed sleeps under a closed lid" --mode=block bash "$0" "$@"
fi
label=$1; shift
log=$S/lid-go-$label.log
lid() {
  busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed |
    cut -d' ' -f2
}
say() { echo "$(date +%T.%3N) $*" | tee -a "$log"; sync "$log"; }
say "start: delays $*; kernel $(uname -r); ac=$(cat /sys/class/power_supply/macsmc-ac/online) battery=$(cat /sys/class/power_supply/macsmc-battery/capacity)%; lid closed: $(lid)"
if [ -z "$LIDGO_DRY" ]; then
  i=0
  until [ "$(lid)" = true ]; do
    i=$((i + 1))
    if [ $i -gt 6000 ]; then say "no lid close in 10 minutes: nothing run"; exit 3; fi
    sleep 0.1
  done
  say "lid closed"
fi
n=0; bad=0
for d in "$@"; do
  n=$((n + 1))
  sleep "$d"
  if [ -z "$LIDGO_DRY" ] && [ "$(lid)" != true ]; then say "run $n: the lid is open: stopping"; break; fi
  out=$S/go30-$label-$n.out
  say "run $n: $d s waited, lid closed: $(lid), starting go 30"
  sync
  t0=$(date +%s%N)
  if [ -z "$LIDGO_DRY" ]; then
    pkexec /usr/local/lib/sleep-drain/sleep-test go 30 > "$out" 2>&1; rc=$?
  else
    echo dry > "$out"; rc=0
  fi
  t1=$(date +%s%N)
  [ $rc -eq 0 ] || bad=$((bad + 1))
  dbg=$(journalctl -b -k -o cat --no-hostname 2>/dev/null | grep -E "local debug: (sleep request|the enclave)" | tail -1 |
    sed 's/.*local debug: //')
  say "run $n: rc=$rc after $(((t1 - t0) / 1000000)) ms, lid closed: $(lid): $(sed -n 2p "$out" | cut -c1-110)"
  say "run $n: $dbg"
  if [ $rc -ne 0 ] && [ -z "$LIDGO_DRY" ]; then
    # The fourth form refuses a sleep whose request the enclave never read, where the head panics: the Mac
    # is alive. No further sleep in this boot; the kernel's account now, and again after its last sample (120 s).
    pm=$S/lid-go-$label-postmortem
    for when in now later; do
      {
        echo "== $(date +%T.%3N) ($when), lid closed: $(lid)"
        for f in sensor touchid stac sleep sleeps hwrng unhandled_messages xarm_failures; do
          echo "diag/$f: $(cat /sys/bus/platform/devices/396400000.sep/diag/$f 2>&1)"
        done
        journalctl -b -k -o short-precise --no-hostname --since "@$((t0 / 1000000000 - 5))" 2>/dev/null |
          grep -E "apple_sep|apple-sleep|PM: |sleep-controller|Lid|macsmc"
      } > "$pm-$when.txt" 2>&1
      sync "$pm-$when.txt"
      say "run $n: post-mortem ($when) saved: $(grep -c 'local debug' "$pm-$when.txt") local debug lines"
      [ $when = now ] && sleep 135
    done
    break
  fi
done
say "done: $n runs started, $bad with a status that isn't 0; waiting for the lid to open"
if [ -z "$LIDGO_DRY" ]; then
  i=0
  while [ "$(lid)" = true ] && [ $i -lt 12000 ]; do i=$((i + 1)); sleep 0.1; done
  say "lid closed: $(lid): the inhibitor ends"
fi
exit $bad
