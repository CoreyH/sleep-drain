#!/bin/bash
# As root, one prompt: the test kernel s2rpr replaced by the rebuilt package (the driver's step notes on), with its
# masked safe entry alone, and selected for the next boot. The loader is not touched.
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
T=/usr/local/bin/test-kernel
{
  echo "\$ test-kernel remove s2rpr"; "$T" remove s2rpr; echo "rc=$?"
  echo "\$ test-kernel install --safe-masked-only s2rpr"; "$T" install --safe-masked-only "$D/linux-s2rpr-7.3.0-s2rpr.pkg.tar.zst" s2rpr; rc=$?; echo "rc=$rc"
  if ((rc == 0)); then echo "\$ test-kernel boot s2rpr --safe-masked"; "$T" boot s2rpr --safe-masked; echo "rc=$?"; fi
  "$T" list; /usr/local/bin/ref-loader status > /tmp/rl.$$ 2>&1; sed -n 1p /tmp/rl.$$; rm -f /tmp/rl.$$
} > "$D/reinstall-kernel.out" 2>&1
chown corey:corey "$D/reinstall-kernel.out"
