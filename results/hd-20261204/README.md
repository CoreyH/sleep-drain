# The PR's head with our patch, 7.3.0-s2rhd (2026-12-04)

RESEARCH.md, "A charger under the lid: the re-entry hangs in the Bluetooth driver's suspend", says what it
is for.

- `kernel-head-dark-wake.patch`: everything changed against aurora-silicon/linux#3534's head of 2026-12-03,
  dea5e8b9 (the PR with `main` merged twice). `results/dw-20261203/kernel-dark-wake.patch` carried over
  (three conflicts, none in substance; one change in the base that is: that head can drop a wake's dark flag
  again, `pm_consume_dark_wake()`, so the reason's writer holds the trace to such a wake's end), and:
  - `drivers/mfd/macsmc.c`: T6000's wake reason bits, as Oliver Gregory's c02b26ef2581 has them. That head
    takes a board's numbering from its device tree, the t600x trees have none, and it falls back to T8140's:
    "lid" at bit 10 (the codec's on T6000), "wifibt" at 23.
  - `drivers/soc/apple/sleep.c`: the record's six bytes in another order at 0x6009..0x600e, so that the two a
    restart takes (0x600d, 0x600e) are the count's high byte and the check byte; the first byte is zeroed
    with the check byte and written after the bytes it stands for, and a panic's one byte isn't written over a
    record whose replacement didn't end. And `apple_sleep_dark_reason()`: one byte at 0x6008 for the reason
    of each wake the SMC's driver gets to, from trace level 1.
  - `drivers/soc/apple/pm_shim.c`, `kernel/power/suspend.c`: the detail records' values in the order that
    puts the one a reader can do without where a restart takes it.
  - The third build (12-04, afternoon; RESEARCH.md, "The PR's head under the lid"), in `kernel/power/suspend.c`
    with one call in `drivers/base/power/main.c`'s watchdog: a detail record 0x38..0x3d for the
    watchdog's panic (crc16 of the stuck device's name and of the name of the function its task waits in) and
    0x37 at an oops that a running trace makes a panic (the last crumb's values and crc16 of the function's
    name). Both are noted where they happen and written by the panic's notifier, when the other CPUs are
    stopped, through `pm_dark_detail()` to the same six bytes.
  - Its second form (12-04, 14:00; RESEARCH.md, "Level 2 on the third build"): 0x35 and 0x36, a record for
    every other panic in a trace, read off the panic's own stack in the notifier (the function an SError
    interrupted, or the one that called `panic()`); symbols for return addresses looked up one byte before.
  - **The fix candidate** (12-04, 14:45; RESEARCH.md, "The panic is an SError"), in
    `drivers/net/wireless/broadcom/brcm80211/brcmfmac/pcie.c`, every line marked local: the prepare callback
    waits up to 5 s for a probe that is under way (the one its resume starts after a deep sleep) and refuses
    the sleep if it isn't done; the callbacks pass over a function a failed probe left without driver data. With it, record 0x34 in `kernel/power/suspend.c`: an SError inside a synchronous
    abort's handling names the function whose access faulted.
- `lid-20261204/`: the lid-and-charger runs on this kernel: `level1-*` on its second build, `level2-*` on the
  third (its first form, package 98a44ca4), `level2b-*` on its second form (package 1f18a9c0),
  `fix-*` on the build with the WiFi wait (package 2ded1b79, 12-07).
- `build.sh`: how it was built (it refuses a tree that isn't dea5e8b9 with exactly that patch). The config
  is s2rdw's with `olddefconfig` and the PM core's watchdog on (`CONFIG_DPM_WATCHDOG`, 60 s): a device
  callback that hangs is a panic, and so a mark in the PMU, where the hang of 12-04 left only a dark screen.
- `package.sha256`: of the package it made (`linux-s2rhd-7.3.0-s2rhd.pkg.tar.zst`, local);
  `direct/install-direct.sh` installs no other under that name.
- Its t600x device trees are **not** the bundle's: `main` changed the CPU frequency tables and the PMP's
  nodes (nothing of the sleep controller's). The kernel runs on the bundle of 11-30 all the same, so that a
  run changes the kernel and nothing else; a bundle with its own trees is a later step.
