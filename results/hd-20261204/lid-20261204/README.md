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

## Level 2, on the third build (13:25 to 13:29)

RESEARCH.md, "Level 2 on the third build". The same in a boot of the third build (package 98a44ca4):
`sleep-test trace 2`, `go 30` at 13:28 (woke), Corey's run with the lid closed at 13:29:39, and the rows
after the Mac had restarted by itself (`uptime -s`: 13:31:35). `level2-*`, named as above; read with
`decode --names FILE --syms FILE` and that boot's two lists. The row after the restart,
`ea a2 07 96 49 00 00`: dark, USB-C_plug; a panic after the suspend-phase crumb of crc16 0x4996,
`0000:01:00.0`, the WiFi function, and no watchdog's or oops's record in its place. The line with the
Bluetooth address is taken out of `level2-journal-go30.txt`.

## Level 2 again, with a record for every panic (13:57 to 14:11)

RESEARCH.md, "The panic is an SError". A boot of the build with records 0x35 and 0x36 (package 1f18a9c0):
`go 30` at 14:09 (woke), Corey's run with the lid closed at 14:11:38 and the charger in at 14:12, the rows
after the Mac had restarted by itself (`uptime -s`: 14:13:36). `level2b-*`. The row after the restart,
`ea b5 96 0b a9 00 00`: dark, USB-C_plug; the record of a panic out of an SError, which interrupted the
function with crc16 0xa90b (`el1_abort`, the handler of a synchronous abort in the kernel); the last crumb's
device has a crc16 that ends in 0x96 (`0000:01:00.0` is one of ten). The lines with the Bluetooth address
are taken out of the journals.

## With the WiFi wait (2026-12-07, 09:36 to 09:45)

RESEARCH.md, "With the WiFi wait". A boot of the build with the wait in the WiFi function's prepare callback
and record 0x34 (package 2ded1b79): `go 30` at level 2 at 09:39 (woke), Corey's run with the lid closed at
09:44:57 and the charger in about a minute later (not timed), the rows after the Mac had restarted by itself
(`uptime -s`: 09:47:57). `fix-*`. The rows after the restart, `ea b1 6e ff 04 00 00` and `a5 29 00 03 80`:
dark, USB-C_plug; the third attempt of that boot (the re-entry after the dark wake) reached the entry's
step 0x29 and panicked at the enclave's sleep request, which got no answer in 5 s (error 110, no reply, no
DEV_DISABLE).
