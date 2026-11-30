#!/bin/bash
# As root, read only: the PMU's scratch at 0x6000-0x601f (aura's local wake breadcrumbs at 0x6008-0x600c) and
# 0x8300-0x831f (the sleep driver's step notes at 0x8308), from the PMIC on nub-spmi0 (/soc/spmi@2920a1300/pmic@f).
O=/home/corey/.local/share/sleep-drain/pr3534-20261130/pmu-$(date +%Y%m%dT%H%M%S).txt
{
  for n in /sys/bus/nvmem/devices/spmi_nvmem*; do
    of=$(readlink -f "$n/of_node")
    [[ $of == */soc/spmi@2920a1300/pmic@f ]] || continue
    echo "device: $n ($of)"
    for base in 0x6000 0x6010 0x8300 0x8310; do
      printf '%s: ' "$base"; dd if="$n/nvmem" bs=1 skip=$((base)) count=16 2> /dev/null | xxd -p -c 16 | sed 's/../& /g'
    done
  done
} > "$O" 2>&1
chown corey:corey "$O"; cat "$O"
