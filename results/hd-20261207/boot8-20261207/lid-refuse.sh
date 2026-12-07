#!/bin/bash
# As root: one deep-sleep entry that stops short of the enclave's SLEEP request, and whether the enclave still
# answers afterwards. It writes to its standard output only (the caller's shell makes the log).
#   pkexec bash lid-refuse.sh open|lid HOW [HOW...] > LOG      (HOW: refuse_late|freezer|devices|platform|processors|core)
# Several HOWs run one after the other and stop at the first after which no read is answered.
# open: at once, the lid as it is. lid: waits 5 minutes for a lid close and starts 1.4 s after it (logind's lid
# handling is inhibited throughout, and until the lid opens again).
# refuse_late: the sleep driver's own test parameter, one sleep: the entry runs through every device's suspend
#   and .enter's checks, staging and SMC step, and is refused at the last check before the enclave's request.
# core, processors, platform, devices, freezer: the PM core's pm_test level: the suspend stops there, waits 5 s and resumes;
#   .enter isn't reached at all.
# Before and after: reads of 128 bytes from /dev/hwrng (rng_current apple-sep), 3 s allowed each. An alarm on
# rtc1 at 90 s is armed first and cleared after, in case the entry isn't refused and sleeps.
# It runs as root from the user's own directory, and so do the helper it calls (sep-mbox-peek, beside it): the
# same boundary as `pkexec bash .../install.sh`, the owner's password for the owner's own files.
if [ -z "$LIDREFUSE_INHIBITED" ]; then
  exec env LIDREFUSE_INHIBITED=1 systemd-inhibit --what=handle-lid-switch --who=sleep-drain \
    --why="a refused sleep entry under a closed lid" --mode=block bash "$0" "$@"
fi
when=$1; shift
case $when in open|lid) ;; *) echo "open or lid" >&2; exit 2;; esac
[ $# -ge 1 ] || { echo "at least one of refuse_late, freezer, devices, platform, processors, core" >&2; exit 2; }
for how in "$@"; do
  case $how in refuse_late|core|processors|platform|devices|freezer) ;; *) echo "$how: refuse_late or a pm_test level" >&2; exit 2;; esac
done
d=/sys/bus/platform/devices/396400000.sep/diag
lid() {
  busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed |
    cut -d' ' -f2
}
probe() {
  local t0 t1 n rc
  t0=$(date +%s%N)
  n=$(set -o pipefail; timeout 3 dd if=/dev/hwrng bs=128 count=1 status=none 2>/dev/null | wc -c); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) $1 lid=$(lid) hwrng: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) sleep=$(cat $d/sleep) sleeps=$(cat $d/sleeps) unhandled=$(cat $d/unhandled_messages)"
}
peek=/home/corey/.local/share/sleep-drain/hd-20261207/sep-mbox-peek
start=$(date +%s)
echo "$(date +%T.%3N) start: $when $*; kernel $(uname -r); mem_sleep $(cat /sys/power/mem_sleep); ac=$(cat /sys/class/power_supply/macsmc-ac/online) battery=$(cat /sys/class/power_supply/macsmc-battery/capacity)%; lid closed: $(lid)"
for i in 1 2 3; do probe before; sleep 0.5; done
if [ $when = lid ]; then
  i=0
  until [ "$(lid)" = true ]; do
    i=$((i + 1))
    if [ $i -gt 3000 ]; then echo "$(date +%T.%3N) no lid close in 5 minutes: nothing run"; exit 3; fi
    sleep 0.1
  done
  echo "$(date +%T.%3N) lid closed"
  sleep 1.4
fi
dead=0
for how in "$@"; do
  if [ $when = lid ] && [ "$(lid)" != true ]; then echo "$(date +%T.%3N) the lid is open: stopping before $how"; break; fi
  # Nothing is suspended unless the alarm is armed and the stop asked for reads back: without the stop the
  # write below is a real deep sleep, and without the alarm nothing ends it. (Since #177's review; the runs
  # of boots 7, 8 and 10 printed the three and went on.)
  rtcwake -d rtc1 -m no -s 90 > /dev/null 2>&1; a=$?
  echo "$(date +%T.%3N) == $how: alarm on rtc1 in 90 s: status $a"
  if [ $how = refuse_late ]; then
    echo 1 > /sys/module/apple_sleep/parameters/refuse_late
    got=$(cat /sys/module/apple_sleep/parameters/refuse_late); want=Y
    echo "$(date +%T.%3N) refuse_late reads $got"
  else
    echo $how > /sys/power/pm_test
    got=$(cat /sys/power/pm_test); want="*\\[$how\\]*"
    echo "$(date +%T.%3N) pm_test reads $got"
  fi
  case $got in $want) set=1;; *) set=0;; esac
  if [ $a != 0 ] || [ $set != 1 ] || [ "$(cat /sys/power/mem_sleep)" != "s2idle [deep]" ]; then
    echo "$(date +%T.%3N) $how: not set up (alarm $a, the stop reads $got, mem_sleep $(cat /sys/power/mem_sleep)): nothing suspended"
    echo none > /sys/power/pm_test; echo 0 > /sys/module/apple_sleep/parameters/refuse_late
    rtcwake -d rtc1 -m disable > /dev/null 2>&1
    break
  fi
  sync
  t0=$(date +%s%N)
  err=$( { echo mem > /sys/power/state; } 2>&1 ); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) $how: the write of mem returned $rc after $(((t1 - t0) / 1000000)) ms${err:+: ${err##*: }}; lid closed: $(lid)"
  echo none > /sys/power/pm_test
  rtcwake -d rtc1 -m disable > /dev/null 2>&1
  # six reads in 3 s; the mailbox's two status words (read-only) after them
  ok=0
  for i in 1 2 3 4 5 6; do
    r=$(probe "after-$how"); echo "$r"
    case $r in *"128 bytes rc=0"*) ok=$((ok + 1));; esac
    sleep 0.4
  done
  [ -x $peek ] && $peek 1
  echo "$(date +%T.%3N) $how: $ok of 6 reads answered"
  sync
  if [ $ok = 0 ]; then dead=1; echo "$(date +%T.%3N) the enclave no longer answers after $how: stopping"; break; fi
done
# while the lid is shut: every 5 s (2 minutes at most), then five more
i=0
while [ "$(lid)" = true ] && [ $i -lt 24 ]; do i=$((i + 1)); probe after-shut; sleep 5; done
for i in 1 2 3 4 5; do probe end; sleep 1; done
[ -x $peek ] && $peek 1
echo "== the kernel's lines since the start"
journalctl -b -k -o short-monotonic --no-hostname --since "@$((start - 1))" 2>/dev/null |
  grep -E "apple_sep|apple-sleep|PM: |sleep-controller|SMC HID Event|hwrng|dcp_power"
i=0
while [ "$(lid)" = true ] && [ $i -lt 6000 ]; do i=$((i + 1)); sleep 0.1; done
echo "$(date +%T.%3N) end, lid closed: $(lid); dead=$dead"
