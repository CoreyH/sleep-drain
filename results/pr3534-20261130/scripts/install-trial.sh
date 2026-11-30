#!/bin/bash
# As root, in one prompt, the loader last: the old kept stock loader and its records removed (the live stock changed with
# the system update, and ref-loader keeps the new one); the PR's kernel installed with a masked safe entry alone; that
# entry selected for the next boot; the second-stage loader swapped for the aura bundle.
set -u
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
T=/usr/local/bin/test-kernel
L=/usr/local/bin/ref-loader
{
  echo "\$ ref-loader verify-recipe"; "$L" verify-recipe; rc=$?; echo "rc=$rc"
  if ((rc == 0)); then
    echo "\$ the old kept stock and its records removed"
    rm -f /boot/m1n1/boot.bin.stock /var/lib/sleep-drain/ref-loader/stock.sha256 /var/lib/sleep-drain/ref-loader/ref.sha256; sync -f /boot/m1n1
    echo "\$ test-kernel install --safe-masked-only s2rpr"; "$T" install --safe-masked-only "$D/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst" s2rpr; rc=$?; echo "rc=$rc"
  fi
  if ((rc == 0)); then echo "\$ test-kernel boot s2rpr --safe-masked"; "$T" boot s2rpr --safe-masked; rc=$?; echo "rc=$rc"; fi
  if ((rc == 0)); then
    echo "\$ ref-loader install --recovery-checked boot.bin.aura"; "$L" install --recovery-checked "$D/boot.bin.aura"; rc=$?; echo "rc=$rc"
    if ((rc != 0)); then echo "the swap did not end with its installed lines: checking the live loader"; "$L" verify-recipe && "$T" unselect; fi
  else
    echo "the loader was not touched"
  fi
  echo "\$ test-kernel list"; "$T" list
  echo "\$ ref-loader status"; "$L" status
} > "$D/install-trial.out" 2>&1
chown corey:corey "$D/install-trial.out"
