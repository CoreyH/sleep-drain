#!/bin/bash
# As root, one prompt: the safe boot's saved logs collected, and the PMU's scratch areas read (not cleared).
D=/home/corey/.local/share/sleep-drain/pr3534-20261130
{ echo "\$ sleep-drain-safe collect"; /usr/local/bin/sleep-drain-safe collect 2>&1 | tail -3; } > "$D/after-run.out" 2>&1
"$D/read-pmu.sh" >> "$D/after-run.out" 2>&1
chown corey:corey "$D/after-run.out"
