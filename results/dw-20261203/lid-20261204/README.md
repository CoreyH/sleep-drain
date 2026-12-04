# The charger under the lid on s2rdw, with crumbs (2026-12-04)

RESEARCH.md, "A charger under the lid: the re-entry hangs in the Bluetooth driver's suspend". Two boots of
`7.3.0-s2rdw` (the second build), each: the rows before, `sleep-test trace LEVEL`, `go 30` as that level's
dry run, the rows after it, then Corey's run (on battery, the lid closed, the charger in about a minute
later, the lid opened two minutes after that: dark, the power key), and the rows read in the regular
kernel after the restart.

- `level1-*`: trace level 1, 10:21 to 11:07. `level2-*`: trace level 2 (the devices one at a time), 11:27
  to 11:55.
- `*-notes-*.txt`: `sleep-test notes`. `*-journal-*.txt`: the kernel's, logind's and systemd-sleep's lines
  only. A lid run's journal ends where the sleep begins: nothing after it reached the disk.
- Read the rows with `direct/dark-crumbs decode --old` (this kernel's layout) and that boot's
  `dark-crumbs names` file, which stays outside the repo.
