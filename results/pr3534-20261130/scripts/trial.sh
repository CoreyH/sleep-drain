#!/bin/bash
# trial.sh ref|pr [SECONDS]   one first-of-boot deep sleep in the test boot, in a series (as root: pkexec)
# trial.sh done               end the series: nothing selected for the next boot, the stock loader back
#
# A local helper for an afternoon's series on a Mac its owner calls a test bench (2026-11-30). In a safe boot of a
# test kernel it first selects the same entry for the NEXT boot too (by writing next_entry in GRUB's environment on
# the boot partition, mounted for that), so that a reset, or a restart after a wake, comes straight back to the test
# kernel. Then it runs ref-sleep's check and one go, and appends one line per event to a log on the boot partition,
# which survives a reset: series.log beside the safe boot's saves.
#   ref: Ante042's reference kernel (entry aurora-test-s2rref-safe), ref-sleep check / go
#   pr:  the PR's kernel (entry aurora-test-s2rpr-safe), ref-sleep --upstream check / go ... --xart-writable-ok
set -u
mode=${1:-}
secs=${2:-60}
RS=/home/corey/src/sleep-drain/ref-sleep
MNT=/run/trial-boot
LOGREL=sleep-drain-safe/series.log
[[ $(id -u) == 0 ]] || { echo "run as root: pkexec $0 $*" >&2; exit 1; }
[[ -f /run/sleep-drain-safe/active ]] || { echo "not a safe boot: nothing done" >&2; exit 1; }
case $mode in
ref) entry=aurora-test-s2rref-safe ;;
pr) entry=aurora-test-s2rpr-safe ;;
done) entry= ;;
*) echo "usage: trial.sh ref|pr [SECONDS] | done" >&2; exit 2 ;;
esac

# A safe boot's own fstab has no /boot line (the hook keeps it unmounted): the disk's fstab is under the overlay's
# lower layer, as sleep-drain-safe and ref-loader read it.
src=$(awk '$1 !~ /^#/ && $2 == "/boot" { print $1; exit }' /run/sleep-drain-safe/lower/root/etc/fstab 2> /dev/null)
[[ -n $src ]] || { echo "trial: no /boot in the disk's fstab (/run/sleep-drain-safe/lower/root/etc/fstab): nothing done" >&2; exit 1; }
with_boot() { # with_boot CMD...: the boot partition mounted at $MNT for one command
  mkdir -p "$MNT" || return 1
  mount -t vfat -o rw,flush "$src" "$MNT" || return 1
  "$@"
  local rc=$?
  sync -f "$MNT"
  umount "$MNT" || echo "trial: couldn't unmount $MNT" >&2
  return $rc
}
note() { echo "$(date -Is) $(uname -r) $*" >> "$MNT/$LOGREL"; }
arm() {
  grub-editenv "$MNT/grub/grubenv" set next_entry="$entry" &&
    [[ $(grub-editenv "$MNT/grub/grubenv" list | grep '^next_entry=') == "next_entry=$entry" ]] &&
    note "armed next boot: $entry"
}
unarm() {
  grub-editenv "$MNT/grub/grubenv" unset next_entry
  note "series done: next_entry cleared ($(grub-editenv "$MNT/grub/grubenv" list | grep '^next_entry=' || echo none))"
}

if [[ $mode == done ]]; then
  with_boot unarm
  /usr/local/bin/ref-loader restore | tail -1
  echo "trial: the next restart is the regular system on the stock loader. Restart now."
  exit 0
fi

case "$(uname -r)" in
7.3.0-s2rref) [[ $mode == ref ]] || { echo "this boot is the reference kernel: use 'ref'" >&2; exit 1; } ;;
7.3.0-s2rpr) [[ $mode == pr ]] || { echo "this boot is the PR's kernel: use 'pr'" >&2; exit 1; } ;;
*) echo "this boot's kernel ($(uname -r)) is neither test kernel: nothing done" >&2; exit 1 ;;
esac

# The running kernel's own modules have to be there: on 11-27 and 11-30 the system's linux-modules-cleanup service had
# moved a test kernel's module tree away between runs, and four sleeps were made by a kernel with none of its modules.
[[ -f /lib/modules/$(uname -r)/modules.dep ]] && lsmod | grep -q '^apple_sep ' ||
  { echo "trial: this kernel's modules aren't there or apple_sep isn't loaded (/lib/modules/$(uname -r)): no sleep; reinstall the test kernel" >&2; exit 1; }

with_boot arm || { echo "trial: couldn't select $entry for the next boot: nothing else done" >&2; exit 1; }
echo "trial: the next boot is selected: $entry"

# The check's own words are kept, and on a failure saved with the boot's log, so that a failed round says why.
CK=/var/log/sleep-drain/trial-check-$(date +%Y%m%dT%H%M%S).txt
mkdir -p /var/log/sleep-drain
failed_check() {
  with_boot note "check FAILED (rc $1)"
  /usr/local/bin/sleep-drain-safe save "$CK" > /dev/null 2>&1 && echo "trial: the check's output and this boot's log are saved"
  echo "trial: the check failed: no sleep"
  exit 1
}
if [[ $mode == ref ]]; then
  "$RS" check 2>&1 | tee "$CK"; rc=${PIPESTATUS[0]}; ((rc == 0)) || failed_check "$rc"
  with_boot note "go $secs: starting"
  "$RS" go "$secs"
  rc=$?
else
  "$RS" --upstream check 2>&1 | tee "$CK"; rc=${PIPESTATUS[0]}; ((rc == 0)) || failed_check "$rc"
  with_boot note "go $secs: starting"
  "$RS" --upstream go "$secs" --xart-writable-ok
  rc=$?
fi
with_boot note "go returned $rc: WOKE (or the sleep was refused: see the log)"
echo
echo "trial: back, ref-sleep returned $rc. This boot's sample is taken."
echo "trial: restart for the next sample (systemctl reboot), or end the series: pkexec $0 done"
