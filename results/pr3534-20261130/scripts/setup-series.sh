#!/bin/bash
# As root, one prompt: the test kernel selected for the next boot, then the second stage swapped for the same aura
# bundle as the run that woke (the stock kept).
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
{
  echo "\$ test-kernel boot s2rpr --safe-masked"; /usr/local/bin/test-kernel boot s2rpr --safe-masked; rc=$?; echo "rc=$rc"
  if ((rc == 0)); then
    echo "\$ ref-loader install"; /usr/local/bin/ref-loader install --recovery-checked "$D/boot.bin.aura-crumbs" > /tmp/rl.$$ 2>&1; rc=$?
    grep -E '^(kept|installed|the stock loader is kept|ref-loader:)' /tmp/rl.$$; rm -f /tmp/rl.$$; echo "rc=$rc"
    ((rc == 0)) || { /usr/local/bin/ref-loader verify-recipe > /dev/null 2>&1 && /usr/local/bin/test-kernel unselect; }
  fi
} > "$D/setup-series.out" 2>&1
chown corey:corey "$D/setup-series.out"
