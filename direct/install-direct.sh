#!/bin/bash
# As root, one prompt (pkexec bash /full/path/to/install-direct.sh [NAME [--remove OTHER]]): the sleep-test helper and
# its polkit rule installed from this directory; the experimental kernel NAME (s2rpr, the default, s2rcf, s2rdw, s2rhd, s2rmn
# or s2r6454: sleep-test's header says what each is) reinstalled with a plain (not safe) entry and selected for the next boot
# (s2r6454 also with the entry that keeps the Secure Enclave's driver out, test-kernel install --nosep, and with the
# reader of the enclave's two words built root-owned from ../sep-words.c for sleep-test nosep); the
# second stage swapped for that kernel's unmodified aura bundle, unless the live one already is that file (over another
# bundle of ours the stock goes back first), and the bundle recorded for sleep-test arm. The kernel packages and
# the bundle are local builds, outside the repo (below). --remove OTHER takes another experimental kernel off /boot
# first, if it is installed: the partition (499 MiB) holds two of them, at about 75 MiB each, beside what is there.
#
# Everything it prints also goes to a new file in /var/log/sleep-drain, which only root can write and anyone can read.
# The first required step that fails ends it, with that step's status, and nothing after it is tried. The order is
# the helper, the kernel, the loader, and the selection last (by the helper's own arm, which checks the loader and
# selects under one lock), so that this run never selects the kernel on a loader that isn't the bundle. If the loader step fails with the stock loader shown in place, a test kernel's selection
# from before is taken back; with a loader that is neither, nothing more is changed and it says not to restart.
set -u
umask 022
trap '' PIPE
[[ $(id -u) == 0 ]] || { echo "install-direct: run as root: pkexec bash $(readlink -f "$0")" >&2; exit 1; }
PATH=/usr/local/sbin:/usr/local/bin:/usr/bin
HERE=$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")
L=/home/corey/.local/share/sleep-drain
NAME=${1:-s2rpr}
case $NAME in
s2rpr) PKG=$L/pr3534-20261130/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst ;;
s2rcf) PKG=$L/cf-20261130/linux-s2rcf-7.3.0-s2rcf.pkg.tar.zst ;;
s2rdw) PKG=$L/dw-20261203/linux-s2rdw-7.3.0-s2rdw.pkg.tar.zst ;;
s2rhd) PKG=$L/hd-20261207/linux-s2rhd-7.3.0-s2rhd.pkg.tar.zst ;;
s2rmn) PKG=$L/mn-20261208/linux-s2rmn-7.3.0-s2rmn.pkg.tar.zst ;;
s2r6454) PKG=$L/pr6454-20261216/linux-s2r6454-7.3.0-s2r6454.pkg.tar.zst ;;
*) echo "install-direct: NAME is s2rpr, s2rcf, s2rdw, s2rhd, s2rmn or s2r6454" >&2; exit 2 ;;
esac
# The packages the repo records by hash: results/<directory>/package.sha256.
case $NAME in
s2rdw) REC=dw-20261203 ;;
s2rhd) REC=hd-20261207 ;;
s2rmn) REC=mn-20261208 ;;
s2r6454) REC=pr6454-20261216 ;;
*) REC= ;;
esac
# The kernels that get the entry without the Secure Enclave's driver as well (sleep-test's NOSEP_NAMES).
NOSEP=
[[ $NAME != s2r6454 ]] || NOSEP=--nosep
OTHER=
if (($# == 3)) && [[ $2 == --remove ]]; then
  OTHER=$3
  case $OTHER in
  s2rpr | s2rcf | s2rdw | s2rhd | s2rmn | s2r6454) ;;
  *) echo "install-direct: --remove takes s2rpr, s2rcf, s2rdw, s2rhd, s2rmn or s2r6454" >&2; exit 2 ;;
  esac
  [[ $OTHER != "$NAME" ]] || { echo "install-direct: --remove $OTHER is the kernel to install" >&2; exit 2; }
  [[ $(uname -r) != "7.3.0-$OTHER" ]] || { echo "install-direct: --remove $OTHER is the running kernel" >&2; exit 2; }
elif (($# > 1)); then
  echo "install-direct: [NAME [--remove OTHER]]" >&2; exit 2
fi
# The bundle. For s2rpr, s2rcf and s2rdw it is the one of 2026-12-03: the aura binary of 11-30 (the first 4063232
# bytes of boot.bin.aura, 26c1a85 unmodified), the six t600x device trees of the PR's build of 11-30 (the same files
# for all three kernels: each build.sh compares them), then the U-Boot installed on 12-03.
# For s2rhd since 2026-12-07 (aurora-silicon/linux#3534 at 784a855d) it is a bundle of its own: aura 1.0.0b20's
# released second stage (aura.bin of aura-1.0.0b20-stage2.zip, its sha256 checked against the release's list) and
# that kernel's own six device trees, which is what the PR's author ran that head on, then the installed U-Boot.
# The head of 12-03 ran on the older bundle's trees; this one's differ in more than tables (results/hd-20261207/).
# For s2rmn (aurora-silicon/linux main at feebf517, unmodified) the same aura 1.0.0b20 with that build's own six
# device trees (results/mn-20261208/bundle.txt): the enclave's node has its second power domain in them.
# For s2r6454 (aurora-silicon/linux#6454 at be6a2431, unmodified) the installed aura's own second stage
# (/usr/lib/asahi-boot/m1n1.bin of aura 1.0.0b20.r140, what the stock bundle starts with) and that build's own six
# device trees (results/pr6454-20261216/bundle.txt): the stock loader with this kernel's trees for aurora14's.
# ref-loader refuses a bundle that doesn't end with the installed U-Boot: after a U-Boot update, build it again.
# The new file has the new U-Boot's bytes: put its sha256 in results/<directory>/bundle.sha256 (and bundle.txt), or the
# check below refuses it.
# While a bundle is installed every Linux boot goes through it, the regular kernel's too.
case $NAME in
s2rhd) BUNDLE=$L/hd-20261207/boot.bin.aura-b20 ;;
s2rmn) BUNDLE=$L/mn-20261208/boot.bin.aura-b20-mn ;;
s2r6454) BUNDLE=$L/pr6454-20261216/boot.bin.aura-b20-6454 ;;
*) BUNDLE=$L/pr3534-20261130/boot.bin.aura-20261203 ;;
esac
T=/usr/local/bin/test-kernel
EMPTY_SHA=e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 # of nothing: a file tar couldn't take out
RL=/usr/local/bin/ref-loader
LOGDIR=/var/log/sleep-drain

install -d -o root -g root -m 755 "$LOGDIR" || exit 1
# The directory has to be root's alone to write: a log opened in one somebody else can write could be a link of theirs.
[[ ! -L $LOGDIR && $(stat -c '%u %A' "$LOGDIR") == "0 drwxr-xr-x" ]] ||
  { echo "install-direct: $LOGDIR isn't a directory only root can write: nothing done" >&2; exit 1; }
LOG=$(mktemp "$LOGDIR/install-direct-$(date +%Y%m%dT%H%M%S)-XXXXXX.log") || exit 1
chmod 644 "$LOG" || exit 1

pending() { # what GRUB has selected for the next boot; unread isn't "nothing"
  local e
  e=$(grub-editenv /boot/grub/grubenv list 2> /dev/null) || { echo "UNKNOWN (GRUB's environment couldn't be read)"; return; }
  grep '^next_entry=' <<< "$e" || echo nothing
}

step() { # step CMD...: the command shown, run, its status shown and returned
  echo "\$ $*"
  "$@"
  local rc=$?
  echo "rc=$rc"
  return $rc
}

main() {
  local f rc live want out first other pin switched=0
  for f in "$HERE/sleep-test" "$HERE/49-sleep-drain-sleep-test.rules" "$PKG" "$BUNDLE" "$T" "$RL"; do
    [[ -f $f ]] || { echo "install-direct: $f isn't there: nothing done"; return 1; }
  done
  # Before anything is changed or removed: the installed test-kernel has to know the option this kernel is installed
  # with (install.sh puts the repo's test-kernel in place; an older one would end at its usage after the other
  # kernel is off /boot), and a kernel with that entry has its bundle on record, not only its package.
  if [[ -n $NOSEP ]]; then
    grep -q -- '--nosep) nosep=1' "$T" ||
      { echo "install-direct: $T doesn't know install --nosep: run install.sh first (pkexec bash $(readlink -f "$HERE/../install.sh")). Nothing done"; return 1; }
    [[ -n $REC && -f $HERE/../results/$REC/bundle.sha256 ]] ||
      { echo "install-direct: no bundle is recorded for $NAME (results/$REC/bundle.sha256): nothing done"; return 1; }
  fi
  # The package is the one the repo records: a build older than the archived patch reads as nothing done here,
  # not as crumbs the reader can't take (found in review, 2026-12-03: the package on disk was the build before).
  if [[ -n $REC ]]; then
    want=$(tr -d '[:space:]' < "$HERE/../results/$REC/package.sha256") || return 1
    [[ ${#want} == 64 && $(sha256sum < "$PKG" | cut -d' ' -f1) == "$want" ]] ||
      { echo "install-direct: $PKG isn't the package results/$REC/package.sha256 names: nothing done"; return 1; }
    echo "the package is the recorded one (sha256 $want)"
  fi
  # And the bundle, where the repo records one (results/<directory>/bundle.sha256): ref-loader takes any bundle that
  # ends with the installed U-Boot, so another build's file under this name would be installed and pinned for this
  # kernel with the wrong device trees (found in review, 2026-12-08).
  if [[ -n $REC && -f $HERE/../results/$REC/bundle.sha256 ]]; then
    want=$(tr -d '[:space:]' < "$HERE/../results/$REC/bundle.sha256") || return 1
    [[ ${#want} == 64 && $(sha256sum < "$BUNDLE" | cut -d' ' -f1) == "$want" ]] ||
      { echo "install-direct: $BUNDLE isn't the bundle results/$REC/bundle.sha256 names: nothing done"; return 1; }
    echo "the bundle is the recorded one (sha256 $want)"
  fi
  step install -d -o root -g root -m 755 /usr/local/lib/sleep-drain || return
  step install -o root -g root -m 755 "$HERE/sleep-test" /usr/local/lib/sleep-drain/sleep-test || return
  step install -o root -g root -m 644 "$HERE/49-sleep-drain-sleep-test.rules" \
    /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules || return
  ls -la /usr/local/lib/sleep-drain/sleep-test /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules
  # The reader of the enclave's power word and the PMGR's wait bit (two read-only loads through /dev/mem), for
  # sleep-test nosep: built here, as root, into the helper's directory, so that the helper never runs a file its
  # caller could have written.
  if [[ -n $NOSEP ]]; then
    [[ -f $HERE/../sep-words.c ]] || { echo "install-direct: $HERE/../sep-words.c isn't there: nothing more done"; return 1; }
    step cc -O2 -Wall -o /usr/local/lib/sleep-drain/sep-words.new "$HERE/../sep-words.c" || return
    step chown root:root /usr/local/lib/sleep-drain/sep-words.new || return
    step chmod 755 /usr/local/lib/sleep-drain/sep-words.new || return
    step mv -f /usr/local/lib/sleep-drain/sep-words.new /usr/local/lib/sleep-drain/sep-words || return
  fi
  # The kernel: one of that name that is installed goes first (its entries are rewritten). The running kernel can't be
  # removed: in a boot of NAME itself the kernel is left as it is, and the rest (the helper, the loader, the selection)
  # is still done.
  if [[ -n $OTHER ]]; then
    # Room first. test-kernel remove takes back a selection of that kernel for the next boot with it.
    if [[ -e /var/lib/sleep-drain/test-kernels/$OTHER ]]; then
      step "$T" remove "$OTHER" || return
    else
      echo "$OTHER isn't installed: nothing to remove"
    fi
  fi
  # Which bundle this kernel was installed for, for sleep-test arm: taken away before the kernel can change, written
  # again below once that bundle is shown as the live second stage. A name outlives a build, and a bundle is one build's.
  pin=/var/lib/sleep-drain/direct/bundle-$NAME.sha256
  step install -d -o root -g root -m 755 /var/lib/sleep-drain/direct || return
  step rm -f -- "$pin" || return
  if [[ $(uname -r) == "7.3.0-$NAME" ]]; then
    echo "this boot is $NAME itself: the kernel is left as installed"
    [[ -f /usr/lib/modules/7.3.0-$NAME/modules.dep ]] || { echo "install-direct: its modules aren't there"; return 1; }
  else
    if [[ -e /var/lib/sleep-drain/test-kernels/$NAME ]]; then
      step "$T" remove "$NAME" || return
    fi
    # $NOSEP unquoted: nothing, or the one option.
    step "$T" install $NOSEP "$PKG" "$NAME" || return
  fi
  # The kernel on /boot is the package's, whichever way it got there: a name outlives a build (s2rhd was the head of
  # 12-03 and is the head of 12-07, both 7.3.0-s2rhd), and in a boot of NAME itself nothing above replaced it. Before
  # the loader is touched: a bundle is built for one kernel's device trees (found in review, 2026-12-07).
  want=$(tar --zstd -xOf "$PKG" "usr/lib/modules/7.3.0-$NAME/vmlinuz" | sha256sum | cut -d' ' -f1)
  live=$(sha256sum < "/boot/aurora-test/$NAME/vmlinuz" | cut -d' ' -f1)
  if [[ ${#want} != 64 || $want == "$EMPTY_SHA" || $live != "$want" ]]; then
    echo "install-direct: /boot/aurora-test/$NAME/vmlinuz (sha256 ${live:-unread}) isn't the package's kernel (sha256 ${want:-unread})."
    [[ $(uname -r) != "7.3.0-$NAME" ]] ||
      echo "install-direct: this boot is an earlier build of $NAME, which can't be replaced while it runs: restart into the regular kernel and run this again."
    echo "install-direct: the loader and the selection are left as they were"
    return 1
  fi
  echo "the kernel on /boot is the package's (vmlinuz sha256 $want)"
  # The loader, before anything is selected: an interruption or a failure here leaves no selection of this run's on a
  # loader that isn't the bundle. What is live is ref-loader's own status to say: it reads the file from the device and
  # fails if it can't. Three cases: this kernel's bundle already (left alone); another bundle ref-loader installed (a
  # kernel's of another build: ref-loader installs only over the stock, so a test kernel's selection is taken back,
  # the stock put back, and then this bundle installed; found in review, 2026-12-07); anything else goes to ref-loader
  # install, which writes only over the stock it can show.
  want=$(sha256sum < "$BUNDLE" | cut -d' ' -f1)
  [[ ${#want} == 64 && $want != "$EMPTY_SHA" ]] || { echo "install-direct: $BUNDLE can't be read: nothing more done"; return 1; }
  echo "\$ $RL status"
  out=$("$RL" status 2>&1)
  rc=$?
  echo "$out"
  echo "rc=$rc"
  first=$(head -n 1 <<< "$out")
  other=0
  if ((rc == 0)) && [[ $first == "m1n1/boot.bin: sha256 $want "*": the bundle ref-loader installed"* ]]; then
    echo "the live second stage already is this kernel's bundle (sha256 $want, read from the device): not written again"
  else
    rc=0
    if [[ $first == "m1n1/boot.bin: sha256 "*": the bundle ref-loader installed"* ]]; then
      other=1
      echo "the live second stage is another bundle ref-loader installed, not this kernel's (sha256 $want): the stock goes back first"
      step "$T" unselect && step "$RL" restore
      rc=$?
    fi
    if ((rc == 0)); then
      step "$RL" install --recovery-checked "$BUNDLE"
      rc=$?
    fi
    # A sleep-test arm that ran between the unselect above and the restore could still select a kernel of the bundle
    # that was live then (its record matched). With this kernel's bundle in place no such arm passes any more, so one
    # more unselect here ends that: nothing of a test kernel's is selected until this run's own arm (review, 12-07).
    if ((rc == 0 && other)); then
      switched=1
      step "$T" unselect
      rc=$?
    fi
  fi
  if ((rc)); then
    # The bundle isn't shown in place, and this run has selected nothing. A selection from before may be pending: with
    # the stock loader shown in place, a test kernel's is taken back (test-kernel unselect leaves any other kind). If
    # the stock can't be shown either, the live loader is something else or unread: nothing more is changed, and
    # ref-loader's words above say what to do before any restart.
    if ((switched)); then
      # The bundle is this kernel's now, and the unselect after the switch failed (an arm holding the lock, say).
      echo "install-direct: this kernel's bundle IS installed (sha256 $want), but a selection for the next boot could not be taken back. Selected now: $(pending). If that is another test kernel, it would boot on a bundle that isn't its own: DO NOT RESTART before 'sleep-test restore' has run and succeeded (it clears the selection and puts the stock loader back), or 'sleep-test status' reads an environment that names no such entry"
    elif "$RL" verify-recipe > /dev/null 2>&1; then
      step "$T" unselect || echo "install-direct: a selection for the next boot could NOT be taken back"
    elif ((other)) && "$RL" status 2> /dev/null | head -n 1 | grep -q ": the bundle ref-loader installed"; then
      echo "install-direct: the live second stage is still the other bundle ref-loader installed: it boots what it booted before. This kernel isn't selected and can't be (sleep-test arm asks for its own bundle)"
    else
      echo "install-direct: the live loader is shown neither as the bundle nor as the stock. Selected for the next boot now: $(pending). DO NOT RESTART before ref-loader status and what it says above are dealt with"
    fi
    return "$rc"
  fi
  # Before it is selected: everything of the kernel still in place, the protection of its modules from the boot-time
  # clean-up as the manager would run it included (test-kernel check; exit 0 only if so). In a boot of NAME itself no
  # install above has looked at that.
  step "$T" check "$NAME" || return
  # The entry without the Secure Enclave's driver, where one was asked for: test-kernel's record has it (check has then
  # looked for it in grub.cfg). In a boot of NAME itself nothing above installed it.
  if [[ -n $NOSEP ]]; then
    grep -q -x -e 'entries=plain,nosep' -e 'entries=plain,safe,nosep' "/var/lib/sleep-drain/test-kernels/$NAME" ||
      { echo "install-direct: $NAME is installed without the entry that keeps the Secure Enclave's driver out: restart into the regular kernel and run this again. Nothing selected"; return 1; }
    echo "$NAME has the entry without the Secure Enclave's driver: sleep-test arm $NAME --no-sep selects it"
  fi
  # The loader is this kernel's bundle (shown above, or just installed and read back by ref-loader): say so to arm.
  printf '%s\n' "$want" > "$pin.new" && chmod 644 "$pin.new" && mv -f -- "$pin.new" "$pin" ||
    { echo "install-direct: $pin couldn't be written: nothing selected"; return 1; }
  echo "recorded for sleep-test arm: $NAME runs on the bundle sha256 $want"
  # The selection, last, by the helper just installed: its arm holds test-kernel's lock while it checks that the live
  # second stage is the bundle ref-loader installed and selects the entry, and its restore holds the same lock while
  # it puts the stock loader back. So a restore can't come between the check and the selection.
  step /usr/local/lib/sleep-drain/sleep-test arm "$NAME" || return
  "$T" list
  ls /usr/lib/modules/
  echo "install-direct: done. The next boot is the experimental kernel $NAME through the aura bundle."
}

main 2>&1 | tee "$LOG"
rc=${PIPESTATUS[0]}
echo "install-direct: exit status $rc; the transcript is $LOG"
exit "$rc"
