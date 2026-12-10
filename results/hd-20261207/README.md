# The PR's head of 12-07 with the trace, 7.3.0-s2rhd (2026-12-07)

RESEARCH.md, "The PR's head of 12-07 with the trace, on a bundle of its own", says what it is for.

- `kernel-head-dark-wake.patch`: everything changed against aurora-silicon/linux#3534's head of 2026-12-07,
  784a855dc50712830bc4b632787a53545d1289e9. It is `results/hd-20261204/kernel-head-dark-wake.patch` carried
  over, **the trace alone**: that head has a wait for the WiFi function's firmware setup, the SMC's dark-wake
  count on a board without a policy and T6000's wake reasons of its own, so ours are dropped. Six of the old
  patch's nine files apply as they are (`kernel/power/suspend.c`, `include/linux/suspend.h` after a context
  conflict, `drivers/base/power/main.c`, `drivers/soc/apple/sleep.c`, `sleep-t6000.h`, `sleep.h`: the same
  changed lines); `drivers/mfd/macsmc.c` keeps the one call that records a wake's reason; the WiFi driver is
  untouched. New in it:
  - `drivers/soc/apple/pm_shim.c`: the enclave's record 0x31 says more (RESEARCH.md, the same section). Its
    flags have bit 7 for this layout and four more: 8 the enclave had read everything sent to it (the request
    too), 0x10 it sent a message before the request that waited while the driver held the receive interrupt,
    0x20 one after it, 0x40 more than one. With no answer the third value is the endpoint of one such message
    (the first after the request, or without one the last before it; 0xff: none).
  - `drivers/soc/apple/mailbox.c`, `include/linux/soc/apple/mailbox.h`: `apple_mbox_send_empty()`, a read of
    the outbox's control word for that bit, made only with the enclave's domain reading on.
  - `drivers/soc/apple/sleep-t6000.h`, beside the notes' switch: this head's note 0x7c (after the entry's last
    steps) is taken out, and the wake's note 0x7b comes after the late state's clocks are put back, not
    before. Upstream has the notes off for T6000, so neither place has run with an SPMI exchange in it.
- `package.sha256`: the package `direct/install-direct.sh s2rhd` installs
  (`~/.local/share/sleep-drain/hd-20261207/`, built by its `build.sh`, which refuses a tree that isn't that
  head with exactly this patch). The config is the one of 12-04 through `olddefconfig`, with the PM core's
  watchdog (60 s).
- `bundle.txt`: the second stage this kernel runs on, and what it was built from: aura 1.0.0b20's released
  `aura.bin` (the release's own sha256 list checked), this kernel's six t600x device trees, the installed
  U-Boot. `ref-loader build` made it; it is installed by `install-direct.sh`.
- `boot1-20261207/`: the first boot of this build (RESEARCH.md, "The PR's head of 12-07 sleeps and wakes
  untraced"). `go30-boot1-l0-{1,2,3}.out`: three untraced deep sleeps, all woke; `journal-boot1-l0.txt` their
  kernel lines; `notes-boot1-before.txt` and `notes-boot1-after-l0.txt` the PMU's rows around them.
  `go30-boot1-l2.out`: the level-2 dry run that didn't come back (its first lines; the Mac restarted);
  `journal-boot1-end.txt` the kernel's last lines before it; `notes-after-restart1.txt` the rows after:
  `ea b1 6e ff 84`, the enclave's sleep request timed out with the request unread, notes `a5 29 00 04 80`.
  The names and symbols of that boot (`dark-crumbs names`, `syms`) aren't here: a 0x31 record needs neither.
- `boot2-20261207/`: the second boot, nothing traced (RESEARCH.md, "Untraced, one lid-and-charger sleep
  works"). `go30-boot2-l0-{1..6}.out` and `journal-boot2-l0.txt`, `-l0b.txt`: six timed sleeps that woke.
  `journal-boot2-lid.txt`, `notes-boot2-after-lid.txt`: Corey's lid-and-charger sleep that worked (a dark
  wake for the charger, the re-entry, a wake at the lid). `journal-boot2-end.txt`,
  `notes-after-restart2.txt`: the lid close of 12:11 that never came back, notes `a5 29 00 09 80`, the
  record's bytes those of the boot before.
- Since 12-07's afternoon the patch is its third form at this head: the enclave's times logged after every
  wake, 35 s for its answer in the head's 5, and a stamp at 0x6008 beside a detail record, unless a trace is on and a wake of the boot
  left its reason there (`direct/dark-crumbs decode` reads it). The earlier form's package was 1551ae8a.
- `boot3-20261207/`: the third boot, on the third form of the patch (package 8c3c41d4), nothing traced
  (RESEARCH.md, "The enclave answers in 14 ms or not at all"). `go30-boot3-l0-{1..10}.out`,
  `journal-boot3-l0.txt`: ten timed sleeps; `go30-boot3-fp-{1..6}.out`, `journal-boot3-fp.txt`: six more,
  each 0.7 s after a `fprintd-verify` began. All woke; the "local debug: sleep request read after" lines
  are the enclave's times. `timing-boot3.txt`: for
  each of the sixteen, when pkexec started the helper, when it wrote `mem` and when the kernel's suspend
  began. `journal-boot3-end.txt`, `notes-after-restart3.txt`: Corey's lid close of 13:27,
  which ended at the enclave's request: the record `b1 6e ff 84` with the stamp 0x11.
- `boot4-20261207/`: the fourth boot, the same package, nothing traced (RESEARCH.md, "A timed sleep under a
  closed lid dies too"). `radio-go.sh`, `go30-boot4-radio-{1..13}.out`, `journal-boot4-radio.txt`,
  `timing-boot4-radio.txt`: thirteen timed sleeps with the radios soft-blocked around the suspend's start,
  all woke. `suspend-boot4-lidopen.out`, `journal-boot4-suspend.txt`: five `systemctl suspend` with the lid
  open, woken by a key, all woke. `journal-boot4-end.txt`, `notes-after-restart4.txt`: Corey's lid close of
  14:22 with the `radios-off` flag removed, which ended at the enclave's request (`b1 6e ff 84`, stamp 0x13).
- `boot5-20261207/`: the fifth boot. `lid-go.sh`, `lid-go-boot5.log`, `go30-boot5-1.out`: timed sleeps under a
  closed lid with logind's lid handling inhibited; the first, 1.5 s after the close, ended at the enclave's
  request (`notes-after-restart5.txt`, `decode-after-restart5.txt`: stamp 0x11, attempt 1), the other four
  never ran. `journal-boot5-end.txt`: the kernel's and logind's lines up to it. `lock-events-boot5.txt`: the
  lock screen's, the fingerprint daemon's and the helper's lines between the lid event and the sleep, picked
  from the full journal by hand (the user's name taken out). (The awake probe's script moved to
  `boot7-20261207/`, where it ran.)
- `boot6-20261207/`: the sixth boot, the fourth form (RESEARCH.md, "The refused sleep's account").
  `lid-go-boot6.log`, `go30-boot6-1.out`: one timed sleep 1.4 s after a lid close, refused after the enclave
  left its request unread for 35 s. `lid-go-boot6-postmortem-{now,later}.txt`: the driver's account at the
  resume and 135 s later (the 32 messages before the request, the samples up to 120 s, the entropy requests
  that went unanswered). `notes-boot6-{before,after}.txt`, `decode-boot6-after.txt`: the record 0x33.
  `journal-boot6.txt`: the kernel's and logind's lines, 15:31:30 to 15:40. `lock-events-boot6.txt`: the lock's
  and fprintd's lines, picked by hand (the user's name taken out). `hwrng-read.sh`,
  `hwrng-read-boot6-lidopen.log`: five root reads of the enclave's random source four minutes after the lid
  opened, all empty (the script as filed writes to its standard output only; as run it made the log itself, as root).
  `status-boot6.txt`: the helper's status before the run.
- `boot7-20261207/`: the seventh boot, the fourth form (RESEARCH.md, "The cause: the gpio power domain goes
  off under the enclave"). `lid-probe.sh`, `lid-probe-boot7.log`: the awake probe through a two-minute lid
  close, every read answered (the script as filed writes to its standard output only; as run it made its
  log itself, as root). `lid-refuse-boot7-open-refuse_late.log`: one entry refused at the driver's last
  check, lid open, by the first version of `lid-refuse.sh` (`boot8-20261207/` has the script): no read
  answered after it. `sep-mbox-peek.c`, `sep-mbox-peek-boot7-after-refuse-open.txt`: the mailbox's two
  control words, read-only through /dev/mem, after that.
- `boot8-20261207/`: `lid-refuse.sh` and `lid-refuse-boot8-open-ladder.log`: the PM core's test levels in
  turn, lid open: freezer and devices leave the enclave answering, platform doesn't.
- `boot9-regular-20261207/`: the regular kernel. `regular-s2idle-check.sh` and its log: the enclave answers
  after a 15 s s2idle sleep; then the installer's last lines for the fifth form.
- `boot10-20261207/`: the fifth form. `lid-refuse-boot10-open-ladder.log` (platform, processors, core: all
  answered), `lid-refuse-boot10-open-refuse_late.log` (answered), `go30-boot10-open-1.out` (a timed sleep,
  lid open: woke), `lid-go-boot10.log` and `go30-boot10-{1..5}.out` (five timed sleeps under one lid close:
  all woke), `journal-boot10.txt` (the fixup's line from the boot, then the kernel's and logind's lines,
  16:28 to 16:39), `journal-boot10-lid.txt` (three plain lid closes, 16:47 to 16:51: all slept and woke),
  `journal-boot10-night.txt` (the night of 12-07: one deep sleep of 16 h 44 min, 85 mW) and
  `sleep-log-night.txt` (the hook's `pre` and `post` lines of that sleep: the gauge's readings),
  `charger-crash-20261208.txt` (12-08, 09:51: the charger under a closed lid, the journal's end, the sleep
  log's line and the PMU's notes after the restart).
- `boot11-20261208/`: the fifth form, trace level 1, radios on. `go30-boot11-dry-1.out` (the level's dry run,
  lid open: woke), `journal-boot11.txt` (10:22 to 10:29: that sleep, then a lid close with the charger
  plugged in under it: dark wake, re-entry, woken by the lid), `sleep-log-lid1.txt` (the hook's two lines),
  `notes-boot11-*.txt` (the PMU's rows before, after the dry run and after the lid run), `status-boot11.txt`.
  `charger-crash-1129.txt` (the boot's last sleep: a lid close and the charger; the wake's reason reads dark,
  `USB-C_plug`, and the last crumb, a record of its own, a main resume phase at `1303000000.phy`: the
  journal's end, the PMU's rows and the row decoded).
- `boot12-20261208/`: the fifth form, radios on, three lid-and-charger runs that all worked (12:18 and 12:41
  at level 2, 12:54 at level 1). `journal-boot12.txt` (four windows: each run and the two dry runs),
  `sleep-log-lids.txt`, `notes-boot12-*.txt`, `go30-boot12-dry-{1,2}.out`, `status-boot12.txt`.
- `boot13-20261208/`: the sixth form's first build that ran (6e39c6f8). Its first sleep, an untraced `go 30`
  43 s into the boot, ended in the phase timer's panic after the wake. `notes-boot13-before.txt`,
  `notes-after-boot13-crash.txt` (read in the regular boot after it), `decode-after-boot13-crash.txt` (record
  0x3f: a wait for `39b028000.pinctrl`), `status-boot13.txt`, `journal-boot13.txt` (the last 20 s that reached
  the disk).
- `boot14-20261208/`: the sixth form's third build (960dae9f). Two plain `go 30`, lid open, on battery: the
  first woke (`go30-boot14-1.out`), the second hung after its wake (`go30-boot14-2.out` has its first line
  only). `notes-boot14-before.txt`, `notes-boot14-after-go1.txt`, `notes-after-boot14-crash.txt` and
  `decode-after-boot14-crash.txt` (read in the regular boot: record 0x3f, phase 6, `1303000000.phy`: its
  callback not returned, or a wait for it with no waiter noted), `status-boot14.txt`, `journal-boot14.txt` (kernel lines from 14:34:20 to the last that
  reached the disk: the whole first sleep, and nothing of the second).
- `boot15-20261208/`: the seventh form's first build (654e039d), whose marks were off on this Mac. Two plain
  `go 30`: the first woke (`go30-boot15-1.out`; the sleep driver's line with ATC3's words is in
  `journal-boot15.txt`), the second hung after its wake. `notes-boot15-before.txt`,
  `notes-after-boot15-crash.txt` and `decode-after-boot15-crash.txt` (the row is the one saved before: the
  same record again, or none), `status-boot15.txt`, `journal-boot15.txt` (kernel lines from 15:16:20).
- `boot16-20261208/`: the seventh form with the marks on (7f7c6a22). Five plain `go 30`: four woke (their
  outputs, the notes after each and each wake's "local debug" lines, `debug-boot16-N.txt`), the fifth hung
  after its wake: `notes-after-boot16-crash.txt` and `decode-after-boot16-crash.txt` (record 0x71, mark 0x30:
  the PHY's resume at its first access to the pipehandler block, the three power words on).
  `journal-boot16.txt`: kernel lines from 15:43:20, and the PHY's probe line.
- `bundle.sha256`: the bundle's hash alone, which `direct/install-direct.sh` checks (since #179).
- Since 12-07, 15:30, the patch is its fourth form at this head (RESEARCH.md, "The fourth form"): a sleep
  request the enclave never read in the 35 s is no longer a panic. The record is 0x33 in 0x31's place, the
  sleep is refused, and after the resume the driver logs the last 32 messages either way with their times
  against the request, then the mailbox and the power word at 10 ms, 100 ms, 1 s, 5 s, 30 s and 120 s
  (the mailbox only while the power word reads on) with whatever went either way since. One such sleep a
  boot: the next deep sleep is refused at the enclave's suspend. Every other failure after the send still
  panics. Its package is 0cfba116; the third form's was 8c3c41d4. `lid-go.sh` here is the script as it runs with this form:
  after a sleep that didn't wake it stops and saves the kernel's lines twice, at once and after 135 s.
  Reading the dump: a "tx" line is a send attempted (written before the mailbox call), and if every line
  reads "after the request" the table of 32 has lost what came before it.
- Since 12-07, 16:20, its fifth form (RESEARCH.md, "A sleep entry that stops short leaves the enclave deaf"):
  the fourth form plus one initcall in `sleep.c` that adds the gpio power domain to the enclave's node in the
  live tree on T6000 (`power-domains = <&ps_sep>, <&ps_gpio>`, as T8103's tree has it), so that `apple_sep`
  keeps that domain on through a sleep's noirq phase. `apple_sleep.sep_gpio=0` on the command line leaves the
  tree alone. Its package is a6fe190e; the fourth form's was 0cfba116.
- Since 12-08, 13:36, its sixth form (RESEARCH.md, "The sixth form"): the fifth plus 70 s for each of a deep
  sleep's six device phases, at any trace level, on two timers pinned to two CPUs (the hardware watchdog has
  90 s after a wake; `pm_dark_phase_secs=0` switches it off). When the time is up: record 0x3f (a task is in
  one of the PM core's waits for another device: that device's crc16 whole, the waiting device's low byte
  after a restart; or, the same device twice, a callback that hasn't returned and nobody waits for) or 0x30
  (neither: the last callback started in the phase, and the function the suspending task waits in), then a
  panic. `drivers/base/power/main.c` notes the waits and each callback's start and return for it. Its
  package is 6e39c6f8; the fifth form's was a6fe190e.
- Since 12-08, 14:20 (RESEARCH.md, "The sixth form's first sleep"): before it panics the timer asks
  `sched_clock()` whether the phase had its time, and one that came early logs that and starts again; a
  callback under way for half the phase's time is the record before a wait for another device; the stamp
  at 0x6008 has the phase in bits 4-6. Its package is 960dae9f.
- Since 12-08, 15:03, its seventh form (RESEARCH.md, "Boot 14"): `pm_dark_mark()`, 28 marks in
  `phy-apple-atc`'s resume path for a DisplayPort-only PHY, record 0x71 (the mark of the callback that holds
  a phase, and ATC3's three power words as the timer reads them; 0x72 where they can't be read), and two log lines per wake (the three
  words at the wake, after its restores and at `.end`; the PHY's mode and whether its domain was noted off).
  It reads three PMGR words and writes no register the sixth didn't. Its package is 654e039d.
- Since 12-08, 15:20 (RESEARCH.md, "Boot 15"): the marks are for `1303000000.phy` by its name (the build
  before asked for a `dp_only` PHY, which this Mac's isn't, and wrote none), 37 of them with the USB side's
  steps, and the PHY says at its probe that they are on. The kernel image is unchanged; the module
  differs. Its package is 7f7c6a22.
- Since 12-08, 15:54, its eighth form (RESEARCH.md, "Boot 16"): ATC3_USB (ps_aon + 0xe8) is in
  `t6000_aon_commit_off[]` with ATC0-2_USB, so a deep sleep's commit lowers it and the wake restores it after
  ATC3_USB_AON: one new write to a PMGR power word on the way in and one at the wake.
  `apple_sleep.atc3_usb=0` skips both; the wake's line says which ("lowered for this sleep: N"). The kernel
  image differs. Its package is 64d1dfb1.
- Since 12-10, 12:22, its ninth form (RESEARCH.md, "Boots 17 and 18"; Pullfrog on #188): the wake raises
  ATC3_USB once, after `t6000_domains_restore()` has ATC3_COMMON back (ATC3_USB_AON is back in the table's
  loop before), not in that loop, and keeps the wait's result: the wake's line says "raised after both
  parents: wait N, word W" (0: the word followed within 5 ms; -110: it didn't). Its package is c7d86462.
  **Built, never installed or run**: what ran on 12-10 is 64d1dfb1 (boots 17 and 18) and 7f7c6a22 (boot
  19, the one on `/boot`).
- `boot17-20261208/`, `boot18-20261210/`, `boot19-20261210/`: 12-10's runs, none of which hung. Boot 17
  (64d1dfb1): the wake from 42 h of sleep (`debug-boot17-long-sleep.txt`), sixteen `go 30` with the write,
  ten with it off (`c1` to `c10`, `boot17-control.txt`). Boot 18 (64d1dfb1, the write off before the first
  sleep, `boot18-control.txt`): ten. Boot 19 (7f7c6a22): sixteen. Each run's output, the notes after it and
  the wake's "local debug" lines.
