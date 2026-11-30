#!/bin/bash
# As root, one prompt (pkexec bash /full/path/to/install-direct.sh [NAME]): the sleep-test helper and its polkit rule
# installed from this directory; the experimental kernel NAME (s2rpr, the default, or s2rcf: sleep-test's header says
# what each is) reinstalled with a plain (not safe) entry and selected for the next boot; the second stage swapped for
# the unmodified aura bundle, unless the live one already is that file. The kernel packages and the bundle are local
# builds, outside the repo (below).
#
# Everything it prints also goes to a new file in /var/log/sleep-drain, which only root can write and anyone can read.
# The first required step that fails ends it, with that step's status: nothing after it is tried, except that a
# failed loader swap takes the selection for the next boot back, so that the experimental kernel isn't booted through
# the stock loader.
set -u
[[ $(id -u) == 0 ]] || { echo "install-direct: run as root: pkexec bash $(readlink -f "$0")" >&2; exit 1; }
PATH=/usr/local/sbin:/usr/local/bin:/usr/bin
HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
L=/home/corey/.local/share/sleep-drain
NAME=${1:-s2rpr}
case $NAME in
s2rpr) PKG=$L/pr3534-20261130/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst ;;
s2rcf) PKG=$L/cf-20261130/linux-s2rcf-7.3.0-s2rcf.pkg.tar.zst ;;
*) echo "install-direct: NAME is s2rpr or s2rcf" >&2; exit 2 ;;
esac
(($# <= 1)) || { echo "install-direct: one NAME at most" >&2; exit 2; }
# One bundle for both: the t600x device trees of the two kernels are the same files (checked when s2rcf was built).
BUNDLE=$L/pr3534-20261130/boot.bin.aura
T=/usr/local/bin/test-kernel
RL=/usr/local/bin/ref-loader
LOGDIR=/var/log/sleep-drain

install -d -o root -g root -m 755 "$LOGDIR" || exit 1
# The directory has to be root's alone to write: a log opened in one somebody else can write could be a link of theirs.
[[ ! -L $LOGDIR && $(stat -c '%u %A' "$LOGDIR") == "0 drwxr-xr-x" ]] ||
  { echo "install-direct: $LOGDIR isn't a directory only root can write: nothing done" >&2; exit 1; }
LOG=$(mktemp "$LOGDIR/install-direct-$(date +%Y%m%dT%H%M%S)-XXXXXX.log") || exit 1
chmod 644 "$LOG" || exit 1

step() { # step CMD...: the command shown, run, its status shown and returned
  echo "\$ $*"
  "$@"
  local rc=$?
  echo "rc=$rc"
  return $rc
}

main() {
  local f rc live want out
  for f in "$HERE/sleep-test" "$HERE/49-sleep-drain-sleep-test.rules" "$PKG" "$BUNDLE" "$T" "$RL"; do
    [[ -f $f ]] || { echo "install-direct: $f isn't there: nothing done"; return 1; }
  done
  step install -d -o root -g root -m 755 /usr/local/lib/sleep-drain || return
  step install -o root -g root -m 755 "$HERE/sleep-test" /usr/local/lib/sleep-drain/sleep-test || return
  step install -o root -g root -m 644 "$HERE/49-sleep-drain-sleep-test.rules" \
    /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules || return
  ls -la /usr/local/lib/sleep-drain/sleep-test /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules
  # A kernel of that name that is installed has to go first (its entries are rewritten); one that isn't is nothing
  # to remove.
  if [[ -e /var/lib/sleep-drain/test-kernels/$NAME ]]; then
    step "$T" remove "$NAME" || return
  fi
  step "$T" install "$PKG" "$NAME" || return
  step "$T" boot "$NAME" || return
  # The loader is left alone only if the live file is the bundle by ref-loader's own status: that reads it from the
  # device and fails if it can't. The hash here, through the page cache, only chooses which of the two to ask for; a
  # status that fails, or names another file, goes the way of a failed swap below.
  want=$(sha256sum < "$BUNDLE" | cut -d' ' -f1)
  live=$(sha256sum < /boot/m1n1/boot.bin | cut -d' ' -f1)
  if [[ -n $want && $live == "$want" ]]; then
    echo "\$ $RL status"
    out=$("$RL" status 2>&1)
    rc=$?
    echo "$out"
    echo "rc=$rc"
    if ((rc == 0)) && [[ $(head -n 1 <<< "$out") != "m1n1/boot.bin: sha256 $want "* ]]; then
      echo "install-direct: ref-loader's status doesn't name the bundle (sha256 $want) as the live file"
      rc=1
    fi
    ((rc)) || echo "the live second stage already is the bundle (sha256 $want, read from the device): not written again"
  else
    step "$RL" install --recovery-checked "$BUNDLE"
    rc=$?
  fi
  if ((rc)); then
    # The loader wasn't swapped, or the bundle isn't shown in place. With the stock one shown in place the selection
    # is taken back; if that can't be shown, ref-loader's own words above say what to do before any restart, and the
    # selection is left alone.
    if "$RL" verify-recipe > /dev/null 2>&1; then
      step "$T" unselect || echo "install-direct: the selection for the next boot could NOT be taken back"
    else
      echo "install-direct: the stock loader could NOT be shown in place: do what ref-loader says above before any restart"
    fi
    return "$rc"
  fi
  "$T" list
  ls /usr/lib/modules/
  echo "install-direct: done. The next boot is the experimental kernel $NAME through the aura bundle."
}

main 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
echo "install-direct: exit status $rc; the transcript is $LOG"
exit "$rc"
