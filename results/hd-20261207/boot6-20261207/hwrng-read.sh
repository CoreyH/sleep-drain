#!/bin/bash
# Awake, as root: does the enclave answer an entropy request now? Five reads of 128 bytes from /dev/hwrng
# (rng_current apple-sep), 5 s allowed each, with the driver's diagnostics. It writes to its standard output
# and to nothing else: the caller's own shell makes the log.
#   pkexec bash hwrng-read.sh > hwrng-read-LABEL.log
# (As run in boot 6 it took a LABEL and, as root, truncated and chowned a log of that name in the user's
# directory, which follows a link put there. Changed in #176; the reads are the same.)
d=/sys/bus/platform/devices/396400000.sep/diag
lid=$(busctl get-property org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager LidClosed | cut -d' ' -f2)
echo "$(date +%T.%3N) start: kernel $(uname -r); rng_current $(cat /sys/class/misc/hw_random/rng_current); ac=$(cat /sys/class/power_supply/macsmc-ac/online); lid closed: $lid"
for i in 1 2 3 4 5; do
  t0=$(date +%s%N)
  n=$(set -o pipefail; timeout 5 dd if=/dev/hwrng bs=128 count=1 status=none 2>/dev/null | wc -c); rc=$?
  t1=$(date +%s%N)
  echo "$(date +%T.%3N) read $i: $n bytes rc=$rc in $(((t1 - t0) / 1000)) us; sensor=$(cat $d/sensor) touchid=$(cat $d/touchid) stac=$(cat $d/stac) sleep=$(cat $d/sleep) unhandled=$(cat $d/unhandled_messages)"
  sleep 1
done
