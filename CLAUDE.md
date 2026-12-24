# sleep-drain: working conventions

Research and tooling for the s2idle battery drain on Corey's 14-inch M1 Pro
MacBook Pro (Omarchy on the omacom/linux-aurora kernel). RESEARCH.md is the
lab notebook: the problem, every night's result, and the findings so far.
PLAN.md is what's next, in order, and how to pick it up: start there.

## Layout

- `sleep-drain-log`: the systemd-sleep hook (installed to
  `/usr/lib/systemd/system-sleep/`). It logs one line per suspend and resume to
  `/var/log/sleep-drain.log`, writes kernel snapshots to
  `/var/log/sleep-drain/<id>/{pre,post}/`, and applies the experiment flags in
  `/etc/sleep-drain/`.
- `sleep-drain-report`: one row per night. `sleep-drain-diff [id]`: what
  happened during one suspend (interrupts, wakeups, power domains).
- `sleep-drain-radios`, `sleep-drain-wake`, `sleep-drain-pcie`, `sleep-drain-pmp`:
  toggle the experiment flags (radios-off, wake-off, pcie-off, pmp-release).
- `pmp-sleep-release/`: an out-of-tree module (C, built against the running
  kernel's headers by `install.sh`) that withdraws chosen PMP report requests in
  each sleep's noirq phase, under the pmp-report driver's lock, as aurora #274's
  patch 6 does. `sleep-drain-pmp` loads and unloads it; nothing loads it at boot.
- `pmp-request.c`: shows the PMP report masks on T600x through /dev/mem,
  read-only. `install.sh` builds it into /usr/local/bin.
- `power-budget`, `wifi-link-budget`: awake A/B tests on the SMC's Total System
  Power. They run as root and restore everything, including the network, before
  exiting.
- `sleep-guard`: powers off instead of suspending when the lid closes on
  battery below a threshold; logind is asked for the power-off and refuses
  it while something blocks a shutdown (a suspend follows). It stands down
  where the next suspend is deep sleep (`mem_sleep` reads `[deep]` and `apple_sep` is bound). `upower-critical.conf`, a UPower drop-in, does
  the same for UPower's critical-battery action at 2%, which by default
  suspends here.
- `sleep-drain-off-after`: a second systemd-sleep hook (installed beside
  `sleep-drain-log`). With `/etc/sleep-drain/off-after` there (its content is
  the minutes, default 25), it arms the PMU's RTC alarm before a suspend on
  battery, or on the charger with the lid closed, and powers off when the
  alarm ends the sleep on battery with the lid still closed, **or with the
  lid open before and after** (an idle suspend that nobody ended: a timed
  test through the hook's own alarm ends in a power-off, lid open or not;
  2026-12-03 lost a session that way). On the charger
  that sleep is ended and started again every N minutes, so that a charger
  pulled while the Mac sleeps is noticed. The session is lost: Corey OK'd that on 2026-11-16. It leaves a
  timed test's alarm (`rtcwake -m no`) and that sleep alone, clears its alarm
  on every other way out, does nothing in a safe boot, and without the alarm
  RTC the sleep goes on as before, and it stands down where the sleep that
  follows is deep sleep (`not-armed why=deep-sleep`: `mem_sleep` reads
  `[deep]` when the hook runs, with `apple_sep` bound: without it aurora22 makes the sleep s2idle by itself, and on a kernel with #6454 alone systemd up to 262 tries `freeze` next). Its times are the alarm RTC's, not the
  system clock's. It logs to `/var/log/sleep-drain-off-after.log`.
  `pkexec /usr/local/bin/sleep-drain-nights on [MINUTES]` and `off` switch
  it, and `sleep-drain-nights` shows it. `off` also calls off a power-off that
  is on its way. Switch it off for a night that is meant to be measured.
- `sleep-drain-alarm.service`: loads the alarm drivers at boot for that hook,
  from the copies `install.sh` builds into `/usr/local/lib/sleep-drain/rtc-alarm/`
  (the three modules of `rtc-alarm-test/` and its `load`). Enabled by
  `sleep-drain-nights on`, skipped in a safe boot. After a kernel update the
  modules don't match, `load` refuses them and the unit fails, harmlessly,
  until `install.sh` runs on the new kernel: it builds them again and starts
  the unit, if it's enabled and the alarm RTC isn't there. While it's enabled,
  a regular boot has the alarm drivers, not the stock ones. Since linux-aurora
  7.3.0.aurora4 (2026-12-03) the kernel has the alarm itself (`rtc_apple_pmu`,
  with its interrupt in the device tree): `load` then loads nothing and says
  so, and the hook, `install.sh` and `sleep-drain-nights` take that RTC as the
  alarm RTC (with `interrupts` in its node; 59 minutes at most, since that
  driver refuses an alarm more than an hour ahead).
- `test-kernel`: installs an aurora kernel package (such as an upstream PR's
  CI build) beside the regular linux-aurora, boots it once via grub-reboot,
  and removes it again, without touching anything pacman owns. With the
  safe-boot hook installed it also writes a second entry for that kernel, a
  safe boot with the Secure Enclave's store asked read-only
  (`boot <name> --safe-sepro`; the line is `sleep-drain-safe sepro-cmdline`'s;
  `unselect` clears a one-shot selection of its own).
  `install --safe-only` writes that entry alone: for a kernel whose own
  enclave driver must never bind with a writable store.
  `install --safe-masked-only` writes a safe entry whose command line masks
  systemd's sleep targets instead (`sleep-drain-safe masked-cmdline`,
  `boot <name> --safe-masked`): for a kernel whose sleep driver makes deep
  the default, so that only a direct write to `/sys/power/state` suspends.
  `install --nosep` is a plain install with one entry more, `aurora-test-<name>-nosep`: the plain line with
  `apple_sep` on the kernel's module blacklist, on the plain image (`boot <name> --nosep`). Not a safe boot, the
  disk is writable: for a kernel that is to refuse a deep sleep without the enclave's driver (#6454). On any
  other kernel a deep sleep in such a boot resets this Mac.
- `ref-loader`: swaps m1n1's second stage (`/boot/m1n1/boot.bin`) for a bundle
  built from another `m1n1.bin` and device trees, and puts the stock one back
  (`build`, `verify-recipe`, `recovery-notes`, `install --recovery-checked`,
  `restore`, `status`). It handles `m1n1.bin` as an opaque file. It installs
  only if its recipe rebuilds the live stock file byte for byte, keeps the
  stock as `boot.bin.stock`, and verifies every write by reading it back.
  While a bundle is installed every Linux boot goes through it, the regular
  kernel's too; `restore` also works from a safe boot, and the way back
  without Linux is from macOS (`recovery-notes`).
- `ref-sleep`: the first deep-sleep attempts with a reference kernel in such a
  safe boot (`check`, `go [SECONDS]`): it needs the safe boot, the S2R driver's
  mailbox line in the kernel log and the bound enclave driver's `diag/xart`
  reading "disabled", then enables the driver, selects `deep`, saves the log,
  arms the PMU RTC and suspends. `ref-sleep --upstream check|go` is the same
  for upstream's `sleep.c` driver booted through aura: the masked safe boot,
  `/chosen/aurora,s2r-mailbox` and the driver's "boot object resumes" line;
  a writable enclave store needs `--xart-writable-ok`. Not installed by
  `install.sh`.
- `direct/`: the deep-sleep trials run by Claude itself, outside a safe boot
  (Corey, 2026-11-30: "can we get it so you can run the tests directly? ...
  let's just run the experimental kernel and hope for the best"). `sleep-test`
  is installed root-owned as `/usr/local/lib/sleep-drain/sleep-test`, and a
  polkit rule (`49-sleep-drain-sleep-test.rules`) lets this Mac's owner run that
  one program through pkexec without a password. It does eight fixed things and
  takes no path: `nosep SECONDS` (one deep-sleep request in the `-nosep` boot of a kernel that is to refuse it,
  `s2r6454` alone: exit 0 only for the write failing with "No such device" and the driver's "refused: apple_sep is
  not bound" line, which the log calls DECLINED, since REFUSED there is the helper's word for a request it didn't
  make; `arm NAME --no-sep` selects that boot; deep is the default in it and every deep request is declined; a
  closed lid's suspend goes through systemd, which up to version 262 then tries `freeze` (s2idle) by its default list, with both
  guards at work, since `apple_sep` isn't bound: not run, so keep the lid open there), `go SECONDS` (one deep sleep with the PMU RTC's alarm, on an
  experimental kernel only, with its modules, a bound `apple_sep`, the loader's
  mailbox and the sleep driver's line required; its exit status is 0 only for a
  wake the driver's "back from sleep" line shows), `arm [NAME]` (select that
  kernel's plain entry for the next boot), `trace LEVEL` (how much `s2rdw` or `s2rhd` traces, 0 to 3; 0 is its default,
  and above 0 the next deep sleep is a dry run of that level), `atc3 0|1` (the eighth form's switch, below: whether a deep sleep lowers ATC3_USB;
  read once per sleep, so 0 goes in before a boot's first sleep), `notes`, `status`, `restore` (the
  stock loader back, nothing selected). The experimental kernels are a fixed
  list of names in the helper (`s2rpr`, the PR; `s2rcf`, its author's test
  branch; `s2rdw`, that branch with our dark-wake patch, `results/dw-20261203/`;
  `s2rhd`, the PR's head with the trace of that patch carried over: 784a855d since 12-07, on a bundle of
  its own, `results/hd-20261207/`; dea5e8b9 before, `results/hd-20261204/`;
  `s2rmn`, aurora-silicon/linux `main` of 12-08 at feebf517 with no local change, the merged #3534 with the gpio fix:
  what will ship, with no notes, trace or records of ours, on a bundle of its own, `results/mn-20261208/`;
  `s2r6454`, aurora-silicon/linux#6454 at its head be6a2431 with no local change, `main` of 12-15 with `require_enclave` on
  the T6000 profile, for that pull request's hardware row, on a bundle of its own, `results/pr6454-20261216/`):
  a new one is a change to it. `direct/dark-crumbs` reads the crumbs `s2rdw` and `s2rhd`
  leave in the PMU's scratch (0x6009-0x600e) through a dark wake and the sleep
  after it, once a level asks for them (the full trace, level 3, ended a sleep
  in a panic on 12-03: step up from 1), and the detail record they leave before
  a panic in a sleep at any level: `names` in the test boot before a run (the names change from boot to boot),
  `decode` with `notes`' 0x6000 row after the restart, `decode --old` for a row `s2rdw` wrote.
  `s2rhd`'s third build also names a function, by the crc16 of its name: where the task of a callback the
  watchdog found stuck is waiting, or where an oops in a trace happened. For that, `dark-crumbs syms > FILE`
  in the test boot too, and `decode --names FILE --syms FILE`.
  **0x600d and 0x600e don't outlast a restart**: `s2rdw`'s records lose the crc's high byte and the
  check byte to it; `s2rhd` puts the count's high byte and the check byte there, and keeps each wake's
  reason at 0x6008. Since 12-07's afternoon a detail record gets a stamp there instead, unless a trace is on and a wake of that
  boot left its reason (the notes' attempt number, bit 7 clear: compare it with the notes and with the row saved before
  the run), the enclave's answer is waited for 35 s
  where the head waits 5, and each wake logs how long the enclave took ("local debug: sleep request read
  after"). Since 12-07, 15:30 (the fourth form) a request the enclave never read in those 35 s is a refused
  sleep, not a panic: record 0x33, the Mac resumes, the journal has the last 32 messages to and from the
  enclave and two minutes of what its mailbox and power word did, and no further deep sleep is staged in
  that boot (restart after it). Since 12-07, 16:20 (the fifth form) it also adds the gpio power domain to the enclave's
  node in the live tree, so that `apple_sep` keeps it on through a sleep (`apple_sleep.sep_gpio=0` on the command line
  leaves the tree alone); that changes the kernel image, which the installer replaces only from another kernel's boot. `s2rhd` also has the PM core's watchdog: a device callback that hangs for 60 s is a
  panic. Since 12-08 (the sixth form) each of a deep sleep's six device phases also has 70 s, at any trace level
  (`pm_dark_phase_secs=0` on the command line: off): then a record and a panic (0x3f: the device the PM core was waiting
  for, whole, and the one it waited for it for, or one device twice for a callback that hadn't returned; 0x30: neither,
  where the suspending task waits), before the sleep's hardware watchdog resets the Mac with nothing said (90 s after a
  wake, 120 s on the way in). No record after a failure is still inconclusive. Since 12-08, 14:20 the timer asks a second
  clock before it panics (one that came early logs "timer came after" and nothing else happens), a callback that stands
  is named before a wait behind it, and the stamp's bits 4-6 are the phase. Since 12-08, 15:03 (the seventh form) a callback that stands and left a mark
  (`pm_dark_mark()`; `phy-apple-atc`'s resume of the HDMI path's PHY has 37, since the build of 15:20: the one of 15:03
  asked for a `dp_only` PHY and wrote none) is record 0x71: the mark, and ATC3's three
  power words as the timer read them (0x72: not read); every wake logs those words and the PHY's mode ("local debug:"). Since 12-08, 16:00 (the eighth form) a deep sleep lowers ATC3_USB
  with the other three ports' USB domains and restores it at the wake (`apple_sleep.atc3_usb=0`: as before): the candidate fix for
  the hang of record 0x71, mark 0x30, which 12-10 couldn't test (no sleep hung that day, with or without it). The ninth form (12-10, built, not
  installed) raises it after both parents and logs the wait's result. The disk is writable in such a boot: a
  sleep that resets the Mac is an unclean shutdown. Installed by hand
  (`pkexec bash .../direct/install-direct.sh [NAME [--remove OTHER]]`: the helper and the rule,
  another experimental kernel off `/boot` first if asked (it holds two), that kernel reinstalled, the aura bundle if it isn't the live one, and the
  kernel selected last; it stops at the first step that fails, with that
  step's status, and its transcript goes to `/var/log/sleep-drain/`), not by
  `install.sh`. `arm` needs the bundle the installer recorded for that kernel as the live second stage (a bundle is one build's), and neither it
  nor `restore` touches a pending selection that isn't an experimental
  kernel's (a safe boot somebody asked for). Undo by
  deleting the rule. A restart still needs Corey, for the disk's password.
- `sleep-drain-safe` and `safe-boot/`: the safe boot for risky experiments
  (A5). `pkexec sleep-drain-safe boot` makes the next restart, once, the
  regular kernel with its own initramfs, whose `sleepdrain-safe` hook makes
  the opened LUKS device read-only and puts RAM overlays on /, /home and
  /var/log. Nothing the session writes reaches the disk, so a hang or hard
  reset can't damage the filesystem; `/boot` isn't mounted. The disk stays
  read-only all session: `pkexec sleep-drain-safe save [PATH...]` writes what
  the boot added (new log lines, new snapshots, the journal, PATHs) as one tar
  to the boot partition, mounted just for that, and `pkexec sleep-drain-safe
  collect` puts it in place after the next regular boot. `boot --no-sep` selects
  a second entry, the same with `apple_sep` on the kernel's module blacklist,
  so that Linux never starts the Secure Enclave in that boot: for a run that lets the SoC go down around the
  enclave, whose store (xART) the read-only root doesn't cover. `boot --sep-ro`
  selects a third, with `apple_sep.xart_writes=0 apple_sep.provision_keybag=0`:
  the driver loads and opens the store read-only (its `diag/xart` then reads
  "disabled", the only proof taken), for a run that needs the enclave gated;
  the fingerprint sensor is left alone in that boot. The regular
  initramfs never gets the hook. The sleep log's `pre` line says `safe=yes`
  for a sleep in a safe boot.
- `sleep-drain-reading`: idle battery readings that can span a reset (E1's
  measurement check). `take` (root) leaves the Mac alone for 10 minutes,
  logging the battery every 10 s, and records the median of the last
  minute, plus smc-peek's raw `BAAC`, `BACC` and `BQCC`, in
  `/var/log/sleep-drain/reading-<time>/`. Then it stops, restarts (into a
  safe boot, if asked), saves and asks for a power-key reset, or suspends.
  `v0` runs V0, one step per boot. It refuses on the charger or with
  anything attached. `install.sh` builds smc-peek for it.
- `pmu-alarm`: reads the PMU's RTC wake alarm on J314s through its nvmem
  interface, and test-fires it awake (`test`, as root) to check the register map
  before the driver port.
- `rtc-alarm-test/`: the PMU RTC alarm driver test on J314s. Out-of-tree
  modules (the alarm `rtc-macsmc`, the integration SPMI controller, and an
  `of_changeset` that describes the alarm in the live device tree), swapped in
  by `pkexec rtc-alarm-test/load` after `make -C rtc-alarm-test`. Undone by a
  restart; not installed by `install.sh`. `pkexec rtc-alarm-test/check`
  then fires one alarm awake and wakes a few rtcwake sleeps with it, saying
  what ended each. Those sleeps skip the systemd-sleep hook; a timed drain
  test arms the alarm with `rtcwake -m no` and suspends through systemd.
  `rtc-alarm-test/spmi-peek.c` reads nub-spmi0's interrupt mask and ack words,
  read-only. `rtc-alarm-test/trace-irq` (root) traces awake alarms with
  kprobes on the SPMI controller and the alarm's handler. Its
  `--zero-fraction` option briefly clears the RTC offset's sub-second part and
  restores it. `rtc-alarm-test/rtc-phase` times the PMU's counter against
  rtc0 (read-only). The kernel's alarmtimer holds the alarm RTC's module once
  it loads, so only a restart swaps it.
- `smc-peek/`: an out-of-tree module (`make -C smc-peek`, against the running
  kernel's headers) that lists the SMC's keys through macsmc, read-only, in
  `/sys/kernel/debug/smc-peek/{keys,values}`. It never writes a key, and reads
  a function key only if `read_funcs` names it. `smc-keys` decodes and diffs
  its dumps, and `smc-keys redact` takes the values that name this Mac out of
  one: every dump goes through it before it's committed.
- `pmgr-peek.c`: reads PMGR registers through /dev/mem, read-only, and refuses
  any address outside the PMGR windows of the live device tree (`--cpu-start`
  adds the CPU-start block's four words). `pmgr-map` builds its address list
  from macOS's device tree (`/boot/macos-session/iodevicetree.txt`) and
  decodes what it reads.
- `rvbar-peek.c`: reads each core's RVBAR (cpu-impl-reg + 0x0) through
  /dev/mem, read-only, on the core itself. `rvbar-look` runs it in a safe boot
  and saves what it printed. Not installed by `install.sh`.
- `sleep-peek`: both of the above as root (`pkexec`), awake and around one
  timed s2idle sleep that goes through the hook; writes
  `results/sleep-peek-<time>/`. Not installed by `install.sh`.
- `no-sep-row` and `sep-words.c`: one row for aurora-silicon/linux#5923. `sep-words`
  (`cc -O2 -Wall -o sep-words sep-words.c`) reads the enclave's power word (0x28e580c00) and the PMGR's
  wait bit for its power gate (0x28e0cc200, which pmgr-peek's windows don't cover) through /dev/mem,
  read-only. `no-sep-row check|go [SECONDS]` (root) needs a `sleep-drain-safe boot --no-sep` boot of the
  regular kernel with deep as its default: it reads the words into `/run/no-sep-row/`, saves, arms the PMU
  RTC and writes `mem`, under systemd-inhibit: a deep sleep without the enclave's driver, which resets other
  M1 Pros. If the write returns, WOKE needs the sleep driver's "back from sleep" line after the run's mark.
  That boot's sleep targets aren't masked: the lid stays open until `go` has run. It writes no register.
  Not installed by `install.sh`.
- `e1-hook/`: the one-way sleep-entry experiments (E1 and E2; PLAN.md, A5). `e1_hook.c` is an
  out-of-tree module (`make -C e1-hook`) that runs at the end of a suspend's noirq pass and, with
  `replay=15`, replays macOS's sleep entry for good: the Mac resets or stays dark, and never wakes.
  `run-floor` is its launcher, one option per rung, each rung adding to the one before
  (`--m1-sep-ro` is the latest); `m1-crumbs` reads the record a run leaves in the PMU after the
  restart, and `--clear` zeroes it. `probe` is the one launcher that isn't one-way: it loads the module
  with `probe=1`, which reads three coprocessor words in the recipe's state and fails the suspend, so
  the Mac is meant to come back (it didn't: with two firmwares stopped the kernel doesn't resume);
  `probe --look` adds `look=1`, which stops nothing and writes no register, only reads; `probe --gate`
  adds one test to the look that changes six power words and writes them back (it didn't come back
  either: treat it as one-way; the PMU carries its result); `probe --pre` adds another, which writes the
  22 clock words the engine's entry writes first, records every read-back and writes them back (it
  came back, and none of the 22 took the write). The rest are one-purpose tools for single reads and
  writes (`recfg-peek`, `recfg-bite`, `wd2-bite`). **`e1-hook/README.md` says what every parameter, option
  and tool does: read it before working here.** What always holds: a one-way run loads only in a
  safe boot and with `oneway=1`; the module won't build or load if a write would touch the
  never-write list (0x28e0802d8, `ps_pmp`; 0x28e700000); the reconfig SRAM's dumps stay out of the
  repo; nothing here is installed by `install.sh`.
- `tests/`: hardware-free checks, one file per tool, each run as `python3 -I -B tests/<name>.py`.
  `tests/README.md` lists what each covers. The two that guard the one-way runs are
  `tests/m1_crumbs_test.py` (the decoder, and `e1_hook.c`'s own table, wait and write functions
  compiled in user space) and `tests/e1a_launcher_test.py` (every `run-floor` option, about 15 minutes;
  option names as arguments run only those);
  `tests/e1_hook_probe_test.py` guards `e1-hook/probe`.
  `tests/mutants.py` breaks that code one way at a time and says what the first of them missed.
- `patches/`: patch series for upstream, kept here for review before they're
  posted. `patches/pmu-alarm-t600x/` is the PMU RTC alarm for omacom/linux-aurora
  (B2); its README says what's in it and how it was checked.
- `results/`: raw output of the awake tests.
- `speakersafetyd-select.conf`: a drop-in for `speakersafetyd.service` (by hand, into
  `/etc/systemd/system/speakersafetyd.service.d/`): selects the daemon's interface on the sound card as
  root before it starts, which aurora-silicon/linux's `macaudio` asks for since ea865dc5. Without it the
  built-in speakers stay locked on `s2rhd`. Not installed by `install.sh`.

## How changes land

- **Who decides what.** Corey, 2026-11-10: "this entire project and codebase is
  yours now. how it is built is entirely you call now and there are no other
  developers or agents in the codebase so make it comfortable for you and you
  alone." So the code, the tests, the docs and these conventions are Claude's
  to shape, for its own use from one session to the next, without asking.
  And later that day, asked to approve a changed register write: "you can
  continue here without waiting for my approval to build new steps/phases. let
  me know when I need to run the safe boot side of things." So a new step of
  the experiments, its register writes included, is built, reviewed and merged
  without waiting, and RESEARCH.md and PLAN.md record what each write is and
  why. What stays Corey's (Claude's reading): they run every safe-boot run
  themselves, so the steps Claude hands over say in plain words what's new in
  that run; and anything posted outside this repo needs their OK each time.
  Claude still asks first before building anything that could outlast a
  restart or damage the Mac (persistent PMU or NVRAM state, the SEP, firmware).
- **Branch → PR → merge**, on CoreyH/sleep-drain. No direct pushes to `main`.
  Pullfrog reviews every PR. Merge with a merge commit, not a squash: commit
  SHAs are cited in RESEARCH.md and in the code. A build that writes to
  hardware also gets one adversarial review by a subagent before it merges;
  its fixes and plain docs changes don't get a second one.
- Merge without asking once the review bots (Pullfrog) have finished on the
  PR's head commit and nothing they raised is left open: Corey's standing OK
  since 2026-11-06. Pass the full head SHA to `--match-head-commit`. Anything
  posted outside this repo still needs Corey's OK each time.
- Nothing is live until it's installed: after merging, run
  `pkexec bash /home/corey/src/sleep-drain/install.sh` (by its full path:
  pkexec doesn't start in the repo; root only through pkexec; from an agent session,
  only while the Omarchy shell is healthy, or the polkit prompt never shows).
- Experiment flags are machine state, not code. Say in the PR or in
  RESEARCH.md which flags a night ran with.
- **m1n1 is off limits to Claude.** Asahi's m1n1 repo asks AI tools not to
  work on it (its AGENTS.md; asahilinux.org/llm-policy). Claude doesn't write,
  change or draft m1n1 code, not even for Corey to type in. Corey decided on
  2026-11-05 that using m1n1 as a tool is fine here, since nothing goes to
  Asahi. Whether Claude may interpret an m1n1 trace is still open: Asahi's
  policy names that case. Corey decided on 2026-11-07 that Claude may read
  Naeem Malik's Linux S2R driver (malik-na/linux-aurora `m1power/s2r-mem`:
  `drivers/soc/apple/apple-s2r.c` and its deep stop in `smp_apple.c`),
  GPL-2.0-only Linux code whose values come from m1n1 traces, crediting him.
  That isn't m1n1 code; m1n1 itself, its patches and scripts, and DeepIdle's
  Aura stay off limits. On 2026-11-13 Corey OK'd reading his second driver too
  (`m1power/s2r-rs1`: `drivers/soc/apple/s2r_seq.rs`, `s2r_rs.rs`), credited.
  It follows the vendor's kernel "as read", not traces: leads to check on
  this Mac, never values for a patch that goes upstream. On 2026-11-12 Corey OK'd the same for the M4 sleep
  drivers in aurora-silicon/linux#1477 and #1664 (`drivers/soc/apple/t6040-sleep.c`
  by fbalazsy, `t6041-sleep.c` by AxxzyWasTaken; `GPL-2.0-only OR MIT`),
  credited; aura itself, which they run under, stays off limits. On 2026-11-23,
  asked about Ante042's working J314s reference (Ante042/linux
  `t600x-s2r-reference`: `drivers/soc/apple/s2r.c`, `S2R-T600X-NOTES.md`,
  `GPL-2.0-only OR MIT`), Corey said: "read whatever you need to read! I don't
  see why I would limit your ambition here, you're in the driver's seat :)".
  Claude's reading: Linux kernel code and notes by others may be read as needed,
  credited, without asking each time; m1n1 and aura, their forks included
  (Ante042/m1n1 too), stay off limits, since that rule rests on Asahi's policy
  and Corey didn't name it. The same day Corey OK'd the next run's clearing of
  the PMGR's "wait for the SEP's power gate" bit (0x28e0cc200, bit 2): a PMGR
  register, not the enclave; writes to the SEP itself still need asking. On
  2026-11-24, after the ninth run found the enclave powered in the no-driver
  boot, Corey chose the tenth run's state from two ("Driver read-only"): a safe
  boot with `apple_sep` loaded and its store writes off (`xart_writes=0`), the
  bit cleared only while the SEP's power word reads off. Clearing it under a
  powered enclave was the other choice and isn't OK'd. The same day Corey had
  a second model (Gemini, through `agy`) argue the result over: read-only,
  "you are in charge, it should only advise you". On 2026-11-26, after the
  tenth run, Corey asked why m1n1 was off limits at all ("this other guy is
  running it just fine, why can't we?") and, asked whether Claude may build
  Ante042's m1n1 branch unchanged and swap `/boot/m1n1/boot.bin` for a first
  try with the old file kept, said "go ahead" (macOS is bootable on this Mac).
  So: running m1n1 and building a fork of it as it is are use, and fine.
  Claude still doesn't open, write, change or draft m1n1 source, and stops if
  a build would need a change; replacing the first-stage loader wasn't asked
  and isn't OK'd. On 2026-11-27 Corey took aura (aurora-silicon/aura, the
  Aurora project's boot loader, which Omarchy's repository now puts in
  m1n1-aurora's place) off the off-limits list: "yes, definitely drop aura
  from off limits". Aurora's own rulebook (aurora-silicon/agent-guidelines,
  `AGENTS.md`) expects agents in its repositories; it applies to anything
  done there. m1n1 (Asahi's, and forks of it) stays as above: that rule
  rests on Asahi's policy.
- **This Mac is a test bench.** Corey, 2026-11-27: "this machine is a test
  bench mostly. I only use it for the occasional meeting in teams", and
  "enclave writes are okay. no worried if we b0rk this computer, you can
  save that as a note going forward." So a risk to this Mac itself (the
  second-stage loader, the enclave's store writable in a test boot, a hang,
  a restore from macOS) doesn't need a fresh OK each time: say what is about
  to happen and go on. Still Corey's: what needs them at the machine (the
  first-stage loader, 1TR, steps in macOS, a system update) and anything
  posted outside this repo.
- **Posts on Aurora's trackers carry no AI attribution**, by its rulebook's
  rule 5 (commits, PRs, issues, comments). Corey, 2026-11-27: "taek it out
  going forward but no need to edit". Each post still needs Corey's OK.

## Experiments

- One variable per night. Compare against the last valid night with the same
  kernel; a kernel update counts as a variable.
- A night is valid only if the laptop was awake on battery right before the
  sleep (`valid=yes` in the log). A sleep that starts on the charger, or charges
  while asleep (by the coulomb counter, not the gauge's energy), doesn't count.
- Short timed sleeps: arm the alarm with `pkexec rtcwake -d rtc1 -m no -s 900`,
  then `systemctl suspend`, so the hook runs. `rtc1` is the kernel's alarm RTC
  since linux-aurora 7.3.0.aurora4 (at most 3600 s ahead; `sleep-drain-nights`
  names the alarm RTC); an older kernel needs `rtc-alarm-test/load` on that
  boot, and the alarm is then on `rtc0`. Compare by `avg_mw_cc`. A deep sleep is
  compared by `avg_mw` instead, over hours: the coulomb counter hardly moves
  while the Mac is in it (RESEARCH.md, 12-01), so `valid=yes` there says less
  than it does for s2idle. Check the wake's kernel lines too: a charger that
  came while the Mac slept shows as a dark wake ("woken for a port with the
  lid closed"; a second commit follows unless another wake event calls the
  re-entry off, so count the line, not the commits), one that came with the
  lid as `USB-C_plug` beside `lid` in the one wake record, with no such line
  (the line needs a record with the port alone and a closed lid; a record with
  both says only that both came within one wake, not which was first: the
  "lid open ... at +N ms in sleep" line beside it is the time the driver
  handled the lid, measured from the suspend's start). One night's `avg_mw` scatters (54 to
  154 mW so far): the gauge steps by 1 mAh and settles after a wake.
- A one-minute lid close is enough to see which power domains switch off
  (`sleep-drain-diff`). Use it to decide whether a night is worth spending.
- The goal is an upstream fix (omacom/linux-aurora), framed as the right
  default for everyone, not only this laptop.
