#!/bin/bash
# Awake, as root: does the enclave answer an entropy request now? Five reads of 128 bytes from /dev/hwrng
# (rng_current apple-sep), 5 s allowed each, with the driver's diagnostics. Nothing is written anywhere else.
#   pkexec bash hwrng-read.sh LABEL
# (As run in boot 6 the log's path was built from LABEL unchecked and opened with ": >", which as root follows
# a link or a "../" in the label to another file. Since #176: the label is checked and the log is created new.)
S=/home/corey/.local/share/sleep-drain/hd-20261207
case $1 in ""|*[!A-Za-z0-9-]*) echo "LABEL: letters, digits and - only" >&2; exit 2;; esac
log=$S/hwrng-read-$1.log
d=/sys/bus/platform/devices/396400000.sep/diag
# A new file or nothing: with noclobber the open is exclusive, so a link somebody put there isn't followed.
rm -f -- "$log"; (set -C; : > "$log") || { echo "$log: not created" >&2; exit 2; }
chown --reference="$S" "$log"
lid=$(busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed | cut -d' ' -f2)
echo "$(date +%T.%3N) start: kernel $(uname -r); rng_current $(cat /sys/class/misc/hw_random/rng_current); ac=$(cat /sys/class/power_supply/macsmc-ac/online); lid closed: $lid" >> "$log"
for i in 1 2 3 4 5; do
  t0=$(date +%s%N)
  n=$(set -o pipefail; timeout 5 dd if=/dev/hwrng bs=128 count=1 status=none 2>/dev/null | wc -c); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) read $i: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) stac=$(cat $d/stac) sleep=$(cat $d/sleep) unhandled=$(cat $d/unhandled_messages)" >> "$log"
  sleep 1
done
sync "$log"
cat "$log"
