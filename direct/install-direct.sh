#!/bin/bash
# As root, one prompt: the sleep-test helper and its polkit rule installed; the experimental kernel reinstalled with a
# plain (not safe) entry and selected for the next boot; the second stage swapped for the unmodified aura bundle.
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
T=/usr/local/bin/test-kernel
{
  install -d -o root -g root -m 755 /usr/local/lib/sleep-drain
  install -o root -g root -m 755 "$D/direct/sleep-test" /usr/local/lib/sleep-drain/sleep-test
  install -o root -g root -m 644 "$D/direct/49-sleep-drain-sleep-test.rules" /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules
  ls -la /usr/local/lib/sleep-drain/sleep-test /etc/polkit-1/rules.d/49-sleep-drain-sleep-test.rules
  echo "\$ test-kernel remove s2rpr"; "$T" remove s2rpr; echo "rc=$?"
  echo "\$ test-kernel install s2rpr (plain)"; "$T" install "$D/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst" s2rpr; rc=$?; echo "rc=$rc"
  if ((rc == 0)); then echo "\$ test-kernel boot s2rpr"; "$T" boot s2rpr; rc=$?; echo "rc=$rc"; fi
  if ((rc == 0)); then
    /usr/local/bin/ref-loader install --recovery-checked "$D/boot.bin.aura" > /tmp/rl.$$ 2>&1; rc=$?
    grep -E '^(installed|ref-loader:)' /tmp/rl.$$; rm -f /tmp/rl.$$; echo "rc=$rc"
    ((rc == 0)) || { /usr/local/bin/ref-loader verify-recipe > /dev/null 2>&1 && "$T" unselect; }
  fi
  "$T" list; ls /usr/lib/modules/
} > "$D/direct/install-direct.out" 2>&1
chown corey:corey "$D/direct/install-direct.out"
