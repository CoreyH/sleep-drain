# The system update of 2026-12-03 and the alarm on the new kernel

linux-aurora 7.3.0.aurora1 to 7.3.0.aurora4 (`7.3.0-4-1-ARCH`), `aura` in `m1n1-aurora`'s place. RESEARCH.md,
"After the update", has the reading.

- `checkupdates-before.txt`: the pending packages as read before the update, from the `edge` repository (the
  update itself moved to `rc`: aurora4, not the aurora6 listed here). `pacman.log.lines`: what it installed.
- `alarm-test.log`: the kernel's own alarm (`rtc1`, `rtc_apple_pmu`) armed 60 s ahead with rtcwake, one
  s2idle sleep through systemd, woke at the alarm's second. Lid open, on battery, `radios-off`.
- `hook-test.log`, `off-after.log.lines`: `sleep-drain-off-after` after #155, set to one minute: armed, the
  alarm ended the sleep, the hook powered the Mac off (the idle case: lid open before and after).
- `shutdown-journal.txt`: the last lines of that boot's journal, systemd on its way down.
- `sleep-drain.log.lines`: the logging hook's lines for both sleeps.
