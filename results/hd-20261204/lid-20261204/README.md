# The charger under the lid on s2rhd, with crumbs (2026-12-04)

RESEARCH.md, "The PR's head under the lid: the charger's wake is on record as dark, and the kernel
panics in the suspend after it". One boot of `7.3.0-s2rhd` (the second build, 12:34 to 12:42), on the
bundle of 12-03: the rows before, `sleep-test trace 1`, `go 30` as that level's dry run (12:38, woke), the
rows after it, then Corey's run (on battery, the lid closed at 12:42:00, the charger in about a minute
later, not timed), and the rows read in the regular kernel after the Mac had restarted by itself
(`uptime -s` there: 12:44:03).

- `level1-notes-*.txt`: `sleep-test notes`. `level1-journal-*.txt`: the kernel's, logind's and
  systemd-sleep's lines only; `level1-journal-boot.txt` is the sleep driver's lines of that boot and
  four of the enclave driver's. The lid run's journal ends where the sleep begins: nothing after it
  reached the disk.
- Read the rows with `direct/dark-crumbs decode` and that boot's `dark-crumbs names` file, which
  stays outside the repo. The row after the restart, `ea a2 29 c7 f3 00 00` at 0x6008..0x600e: the wake
  was found dark with USB-C_plug alone in the SMC's record; a panic after a crumb of the suspend phase
  whose device has crc16 0xf3c7, `28e080000.power-management:power-controller@248` in that boot's list.
