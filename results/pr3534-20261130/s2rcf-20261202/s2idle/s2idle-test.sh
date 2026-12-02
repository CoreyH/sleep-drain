#!/bin/bash
# s2idle-test.sh [SECONDS]   one s2idle sleep (freeze) on the running experimental kernel, the PMU RTC's alarm armed (root)
# 2026-12-02: does s2idle wake at all on 7.3.0-s2rcf? systemd falls back to it when the write of "mem" fails.
set -u
umask 022
PATH=/usr/local/sbin:/usr/local/bin:/usr/bin
secs=${1:-60}
[[ $secs =~ ^[1-9][0-9]{1,2}$ ]] || { echo "SECONDS: 10..999"; exit 2; }
case $(uname -r) in 7.3.0-s2rcf|7.3.0-s2rpr) ;; *) echo "not an experimental kernel"; exit 2 ;; esac
L=/var/log/sleep-drain/s2idle-test-$(date +%Y%m%dT%H%M%S).log
exec > >(tee -a "$L") 2>&1
rtc=
for r in /sys/class/rtc/rtc*; do [[ $(cat "$r/name" 2>/dev/null) == apple-pmu-rtc* ]] && rtc=${r##*/}; done
[[ -n $rtc ]] || { echo "no PMU RTC"; exit 3; }
trap 'echo 0 > /sys/class/rtc/$rtc/wakealarm 2>/dev/null' EXIT
echo "$(date -Is) kernel $(uname -r), battery $(cat /sys/class/power_supply/macsmc-battery/status) $(cat /sys/class/power_supply/macsmc-battery/capacity)%, alarm $secs s on $rtc"
rtcwake -d "$rtc" -m no -s "$secs" || { echo "couldn't arm the alarm"; exit 3; }
echo "s2idle-test $$: writing freeze" > /dev/kmsg
sync
t0=$(date +%s)
echo freeze > /sys/power/state
rc=$?
t1=$(date +%s)
echo "$(date -Is) the write of freeze returned $rc after $((t1 - t0)) s"
dmesg | sed -n "/s2idle-test $$: writing freeze/,\$p" | grep -E 'PM: |wake|apple-sleep|macsmc.*(record|prepare)|s2idle' | tail -20
exit "$rc"  # added after the run of 15:41 (Pullfrog on #147): the write's status, not the pipeline's
