# Plan

Last updated 2026-12-24. RESEARCH.md is the lab notebook: what we found. This
file is what we do next, in order. Update it at the end of every session, in
the PR with that session's work.

## Pick up here (2026-11-30)

Read this first. "Where things stand" below is the long record and its order of work is superseded by
this section where they differ.

**What is known about the entry** (RESEARCH.md, the sections dated 2026-11-18 and -19):
- The replay commits and the engine starts A2 at once: phase 4, its first handshake raised and
  unanswered. The restart is the engine's watchdog and nothing else: WD2 at 30 s, or WD1's marker at
  70 s (90 s with the older count) where a run arms it. B2 never zeroes WD1's count.
- B2 never reaches its power-downs: the keyboard's PWM, behind the tenth word B2 switches off, blinked
  for all 70 s (run B). So B2 is held in its ops 1 to 6 or in the first handshake; which isn't shown.
- 0x2922c0044, B2's first poll (bit 2 set, then bit 3 clear): its low bits count the complexes that
  are down (a fit to four readings from four runs: 000 awake; 011 with CPU0 up and both P complexes
  down; with CPU7 up and CPU0's and ECPM's power words off, 001 right after ECPM's poll on 11-18
  and 011 half a second after it on 11-19, whose own first sample was lost: no run has seen the
  word change). So bit 2 would be all three down, and no core can read it set. **Open since
  2026-11-23:** the reference driver says dispext0's fabric handshake sets bit 2. The ninth run made
  that handshake on both display blocks with CPU0 up and read the nibble 8 in every sample: as made
  here, before the commit, it doesn't. Each complex's own down sequence runs to its end when
  its cores are gone (state word 0x1a; the E complex's too, read 2026-11-19). Bit 3 was set in
  every reading that kept it.
- The tenth run (2026-11-26), observed: in step 7 the SEP's power word read actual 0 (`apple_sep` bound
  read-only), the PMGR's wait bit for its power gate (0x28e0cc200 bit 2) was cleared and read back
  clear, 0x2922c0044 read 8 on both sides of that write, and the light still blinked to the marker.
  Neither word is read again before GO, and the run changed three other things: it is a result of the
  combined recipe, not a finding about the wait alone.
- So with a core up the gate is closed because the core is up, and the stall of runs A and B is in
  the state no core sees: the last complex's sequence not finishing, or B2 past its first poll and
  held at op 3, op 6 or the first handshake, before its tenth SIO word (the light).
- With every core in its WFI: the alarm fires at its time and nothing follows; CPU0 doesn't come back
  for its own timer; the restart comes at the marker's time all the same.
- CPU0's RVBAR reads 0x00100100059e4001 under m1n1-aurora: bit 0 set, the address 0x100059e4000. The
  other seven have the same address with bit 0 clear (`results/rvbar-20261119/`).
- Nobody has macOS's commit state for a T600x. Upstream's `sleep.c` has no T6000 entry (as of
  2026-11-27: olivergreg has one working on a branch, not yet a PR). Ante042's reference branch, with an
  m1n1 of their own, completes the entry and wakes a J314s: reported 2026-11-22, **and reproduced on this
  Mac on 2026-11-27** with their second stage and the stock first stage (one sleep). That is the
  reference setup's result here, not support in upstream's `sleep.c`. The entry's data went up as a
  comment on 2026-11-19.
- A record's bytes: 0x6008-0x600c have carried across the restart every time; 0x600d and 0x600e were
  lost in both runs that wrote them, though awake they take a write. Use the first five.
- The SMC's keys across a one-way run say nothing: after four runs and after a plain restart they
  differ only by the charger and the battery.
- No AP wake source that the masks left open is the hold: with all seven mask words written ones
  (every named source read back masked, the PMU's included) the light blinked to the marker's
  restart (`results/wake-all-20261120/`).
- Linux's own deep idle ("CPU PD": retention on, ACC_OVRD untouched) moved no complex's state word
  and not the gate word in 12 s of samples awake (`results/idle-watch-20261120/`). Bit 0 of CYC_OVRD,
  which the recipe sets as macOS does, is "disable WFI retention": a core down that way has only its
  reset vector to come back to. Untried: a last core with ACC_OVRD's deep-sleep fields and retention
  left on, which might go down in the engine's sense and still return to look.
- macOS's *state* at its commit has never been read on a T600x; the recipe copies its writes. On T8103
  that state, read under the m1n1 hypervisor in both systems, showed 54 words differing (Naeem Malik,
  2026-11-16).

**2026-12-24, 14:00: the monitor hang has its cause and its fix upstream, and the reporter's 10-core J316s sleeps too.
Read this block first; it replaces item 2 of 12-22's Next (no test day to build for).**

- **The hub hang (#5638) is aurora-silicon/linux#7720** (MrOlegTitov, merged on `main` 12-22): the sleep code
  restores the pins behind the pin controller's register cache, so the USB-C port controllers' interrupt is live
  again after the wake and masking it is skipped. Procee's J314s: 0 of 2 without it, 8 of 8 with it, three of
  the eight a direct comparison. **The same fault hangs a J314s whose charger is moved while the screen goes
  dark** (#5619: 2 of 2 without; 0 of 19 with, 17 of them with the charger moved in the window that
  matters, two before the freeze). The 7.3 backport is #8109, open; Omarchy carries the fix by itself (below).
- **#5923:** its reporter's own J316s (10 cores, panel, 13.5/27.2, aurora21, `apple_sep` read-only) woke 6 of
  6, one of 9 h 08 at about 88 mW by their figure. With the J314s of 12-22, two 10-core Macs pass on the
  packaged kernel. pomeranceu hasn't answered.
- **Where the fixes are** (read 12-24): `release/7.3.0-neo` at 424ca6ba has #6454, #6206 and #6723, not
  #7720 and not #6332's device tree; **Omarchy's next package, aurora22** (omarchy-pkgs#6561,
  open, pin 06e433ef), has #6454 and #7720 in its source, by its own carries; not #6206, #6723 or #6332.
  Edge's package is still aurora21.
- **Next:**
  1. aurora22 on edge: the update (Corey's call), then `install.sh`. The guards' fix it needs, since it has
     #6454 (item 6 of 12-16), is made: both stand down for `[deep]` only with `apple_sep` bound. (Without it aurora22 falls back to s2idle
     in the kernel, "deep sleep vetoed by the platform, suspending to idle"; systemd 263 drops its own retry with `freeze`.) It ends the charger caution below, not the monitor one.
  2. A package with #6454, #6206, #6723 and #7720 (or equal carries: read the recipe's `_commit`, not the PR list):
     with Corey's USB-C monitor, a timed sleep just after plugging it in (the case #7720 handles), and one more
     with it left in.
  3. The proposal to omarchy-mac-pkgs for deep by default waits, as on 12-22, for that package to pass on both
     known failures: pomeranceu's J314s (10 cores, 27.0, panel, driver bound) and a monitor on a USB-C hub.
  4. Until then on this Mac: no sleep with a monitor attached; on aurora21, no charger plugged or pulled as the
     lid closes.
- **Touch ID works again:** enrolled again 12-24 13:46, `verify-match` after it. It had refused in nearly every boot
  since 12-14: the enclave listed no identity and the owner and user catacombs didn't load, while fprintd
  still listed the finger (aurora-silicon/linux#4257's case). The stored files were last written on 11-30, the
  first day of the test kernels; the cause isn't shown. The old files are in `/var/lib/touchid-backup-20261224`
  (root only). Open: whether it outlives a restart ("restored 1 enrolled" in the next boot's log).

**2026-12-22, 13:20: this Mac is on aurora21, a 10-core J314s wakes with its panel on, and the focus moves
to getting deep sleep back as Omarchy's M1 Pro default. Read this block first, then the one of 12-17 below.**

- **This Mac:** `linux-aurora` and its headers 7.3.0.aurora21-1 and `aura` 1.0.0b21.3-1 from edge, by
  `pacman -U` at 13:10 (Corey's OK; `results/edge-20261222/packages.txt`; signatures good, `ref-loader
  verify-recipe` matches the live boot.bin, e4df36b6...). First boot 13:12: `mem_sleep` `s2idle [deep]`,
  `apple_sep` bound, no failed unit. Corey ran `omarchy update` just before (omarchy 4.6.2rc1-1). The way
  back: aurora14 and aura b20.r140 are in `/var/cache/pacman/pkg`.
- **The camera outlives a deep sleep on aurora21** (12-22, one lid close on battery, 14:52:17 to 14:54:44): 30
  frames before it and 30 after, in one boot. On aurora14 both captures tried after a deep sleep (12-15, two
  boots) failed at `VIDIOC_STREAMON`, and Corey found the camera dead after the sleeps up to 12-22.
  `install.sh` ran at 13:48. aurora21's J314s tree has #6362's `dart dapf`; it has neither #6454 (no
  `require_enclave` on `t6000_sleep_soc`: without the driver it still resets), nor #6332, #6206, #6723.
- **The stock loader changed with aura**, so `ref-loader`'s and `direct/`'s records (c8e2c27b) are the old
  package's: retire them as on 12-14 before any test kernel's bundle goes in.
- **#5923, 12-22 09:07Z (theclifmeister):** a 10-core J314s, panel on, 13.5/26.6.2, `apple_sep` bound
  read-only, on aurora21: 12 of 12 deep sleeps over 5 boots. So 10 cores, the panel and 13.5 together don't
  reset. The one unit left that resets with the driver bound and only its panel is pomeranceu's (10 cores,
  13.5/27.0, own build of `main`); it has been asked to run the packaged kernel.
- **External monitors** (#5638, #6206 merged 12-19, #6723 merged 12-19): without them, deep sleeps with two
  monitors attached (HDMI and USB-C DP) reset a J314s (0 of 8 woke). #6206's own rows left 3 resets in 21
  unlocked sleeps; the boots that reset had a USB-C display routed before the DRM device was registered (an
  association, by #6723's text), the order #6723 rules out. With it 12 of 12 woke: the same two monitors, one
  30 s RTC sleep per boot, on a test build at bccee6ed (#6723's patch
  as merged by patch-id, an earlier form of #6206, and #2837 as it was before its merge), not on `main`. Still failing with both: Procee's monitor on a USB-C hub, 0 of 2, stuck early in the wake by the
  timing; HDMI alone woke 1 of 1 there, the hub without a monitor 1 of 1.
- **Why this is the focus:** #329's README keeps s2idle (about 1.9 W here) for every M1 Pro until deep is safe
  there by default, "the kernel refuses it without a bound Secure Enclave ... and 10-core Macs pass it". The
  first half is merged and in no package yet; the second has its first panel-on pass.
- **Next:**
  1. **Done (above).** After Corey's meeting: `install.sh`; then in one boot frames from the camera, a lid close of a minute,
     and frames again (the first capture tells a camera that never started from one the sleep broke).
  2. **The week of 12-28, on a day Corey picks: Corey has a USB-C monitor.** Built before that day, near it:
     `main` of then (#6206 and #6723 in), and the same with `s2rhd`'s recorder carried over. Rows, a timed sleep
     each, the lid open: nothing attached; the monitor over USB-C alone (the failing row has an active display
     on `28cc00000.dcp`, so note which DCP it takes); the same again in a fresh boot. A reset then goes to the
     recorder's build. Procee's failing display is HDMI behind a USB-C hub and Ante042's 12 of 12 had a USB-C DP
     monitor beside an HDMI one, so a USB-C monitor alone is a row nobody has posted in either thread as read
     on 12-22: a wake here wouldn't clear the hub's case. Until then no sleep on aurora21 with a monitor
     attached (no #6206: 0 of 8 woke elsewhere). If the monitor row can't be run: a build with pomeranceu's
     compiler and config on this Mac; a reset would point at the build, a wake wouldn't clear it (8 cores).
  3. When a package has #6454, #6206 and #6723, and these pass on it: pomeranceu's J314s (10 cores, 27.0,
     panel, driver bound) and a sleep with a monitor on a USB-C hub (#5638). Then propose deep as the default again in omarchy-mac-pkgs,
     with the table (each post needs Corey's OK). Then also the guards' fix (item 6 of 12-16).
- **The nights on aurora14, all deep, all `valid=yes`, woken by the lid:** 12-17 13:11 to 12-21 13:58, 96.8 h,
  8493 mWh, **88 mW**; 12-21 14:12 to 12-22 13:00, 22.8 h, 2394 mWh, 105 mW. The five long ones on aurora14
  pooled: 177.1 h, 14694 mWh, **83 mW**. Nine lid closes, nine wakes on that kernel.

**2026-12-17, 12:45: #6454 is merged, and Omarchy has merged an s2idle default for M1 Pro that no package has yet. Read
this block first, then the one of 12-16, 13:25 below.**

- **aurora-silicon/linux#6454 merged** on 12-16, 16:06Z, as 658d40bf; be6a2431 is the pull request's head,
  the commit tested here. DjDeveloperr's core review names this Mac's row as its hardware evidence
  ("passed both ways ... the same Mac that reset in #5923").
- **The packages, read 12-17 13:00:** this Mac runs linux-aurora 7.3.0.aurora14-1, put in by hand from
  edge; its configured channel, rc, offers 7.3.0.aurora11-1 and `omarchy-mac` 0.2.13-4. Edge has
  7.3.0.aurora18-2 (built 12-16 22:24 CET; pin 18caeca8 of 12-15 15:00Z), which has neither #6454 nor
  #6362 (#6362 merged as 8e612582 three hours after that pin), and `omarchy-mac` 0.2.14-1, whose pin is
  seven commits before #329's merge. So no published package has any of the three.
- **omacom/omarchy-mac-pkgs#329 merged** (scottjones, 12-16, 21:12Z; his note on #5923 of 12-17, 02:22Z):
  from the first `omarchy-mac` build that has it (none yet: until one is installed an edge M1 Pro still
  takes deep by default, and his note's `mem_sleep_default=s2idle` is the way around it), the package
  has a boot unit and a pacman hook that write `s2idle` to `mem_sleep` on every
  T6000, whatever the enclave's state, because 10-core Macs on the 13.5 stub reset with the driver bound.
  Deep is an owner's opt-in (`/etc/omarchy-mac/m1-pro-deep-sleep`, or `mem_sleep_default=deep` on the
  command line), kept only while an `apple_sep` device is bound when the unit looks.
- **This Mac is not touched by it: `omarchy-mac` isn't installed here** (`pacman -Q`: not found). `mem_sleep` still reads `s2idle [deep]`. If the
  package is ever installed here, create the opt-in file first, or the hook switches this Mac to s2idle at
  the install, where `off-after` powers it off after 25 minutes on battery. Whether the unit, which runs
  early in a boot, finds the enclave bound by then on this Mac isn't known: check `systemctl status
  omarchy-mac-m1-pro-sleep` and `mem_sleep` after the first boot with it.
- **What it means for the goal:** once that build is out, an M1 Pro with `omarchy-mac` sleeps in s2idle
  unless its owner opts in, so the s2idle drain this project began with is what those Macs get. This Mac's deep-sleep rows (8 cores,
  13.5/26.6.2, panel on: seven lid closes on aurora14, seven wakes) are evidence for the opt-in on that
  configuration, and the 10-core/13.5 resets are what keeps the default where it is.
- **The night:** lid closed 12-16 15:11, opened 12-17 12:08: 20.9 h, 42670 to 41633 mWh, **50 mW**, 76% to
  74%, `valid=yes`, flags `radios=on wake=on pcie=on pmp_release=-`, `off-after` on (it stands down for
  deep). One commit, woken by the lid alone (`SMC.OutboxNotEmpty`, "woken for the lid, which is open").
- **Next:** nothing of ours is owed upstream. Watch for: an edge kernel whose pin has 658d40bf (#6454: then the
  guards' fix, item 6 below) and 8e612582 (#6362: then the camera after a deep sleep), checked against the
  recipe's `_commit`, not the version number; an `omarchy-mac` build with #329; the 10-core J314s in #5923.

**2026-12-16, 13:25: #6454's row is run: declined without the driver, a wake with it. Read this block
first, then the one of 11:45 below.**

- **Both results are in** (RESEARCH.md, "The #6454 row", `results/pr6454-20261216/`): `7.3.0-s2r6454`,
  be6a2431 unmodified. Without `apple_sep` the request failed with ENODEV after 1 s and the driver's
  "refused" line, from the same two enclave words as on 12-15; with it bound, a 30 s deep sleep woke after
  31 s on the alarm. One request each.
- **The Mac:** stock loader restored (13:20), nothing selected. `s2r6454` is on `/boot` where `s2rhd`
  was (`s2rhd` is gone from it).
  A restart is the regular kernel on the stock bundle; until then the session runs `7.3.0-s2r6454`.
  `s2rhd` back, if it is wanted: after that restart, from the regular kernel (the installer won't remove
  a running kernel), `install-direct.sh s2rhd --remove s2r6454`, which also swaps the bundle and selects
  `s2rhd` for the boot after.
- **Next:**
  1. **The row is posted on aurora-silicon/linux#6454** (12-16, 13:24; Corey: "yes, go ahead and post it";
     the head was still be6a2431): https://github.com/aurora-silicon/linux/pull/6454#issuecomment-7770526473
     (the text: `~/.local/share/sleep-drain/drafts-20261216/linux-6454-row.md`). Watch the pull request: the
     readiness bot should count the row; a code owner's review is the other thing it waits for. A push
     after be6a2431 would want the row again at the new head.
  2. The camera after a deep sleep, once an edge kernel carries #6362 (it isn't in be6a2431).
  3. The matching control for the 12-15 run, only if a thread asks. #6454's row answers most of what it
     would: the same words, the same request, declined.
  4. The 10-bit note Omarchy showed in the test boots: only if it shows on a packaged kernel.
  5. **Done, 13:41: the row's lid note is corrected upstream** (Corey: "yes, go ahead and edit it"; the
     edit is marked in the comment). It said a closed lid leaves a no-driver Mac
     awake; by systemd's default `SuspendState` (`mem standby freeze`) the declined `mem` is followed by
     `freeze`: an attempt at s2idle, which may fail too (12-02's did). Not run. A run, only if the thread asks,
     would be the `-nosep` boot again with `pkexec rtcwake -d rtc1 -m no -s SECONDS` (`rtc1`: the alarm RTC
     there, and rtcwake's default is `rtc0`) and, once that has armed, `systemctl suspend`: two password prompts
     (the bundle back in the regular boot; rtcwake's in the `-nosep` boot, which the helper's rule doesn't
     cover) and two restarts. That run checks systemd's fallback with the lid open, and is to be recorded
     as that: a lid close also goes through logind's lid policy (ignored on external power here).
  6. **The guards and a declined deep sleep**: `sleep-guard` and `sleep-drain-off-after` take `[deep]` in
     `mem_sleep` for "the next sleep is deep". With #6454 in a packaged kernel and `apple_sep` not bound
     systemd's retry, if it gets in, makes that sleep s2idle, and neither guard acts. Fix when a packaged kernel has
     #6454, scoped to that refusal: on a kernel with the guard, stand down only if the enclave's driver is
     bound as well. (Any failed deep request is retried as `freeze` the same way, 12-02's EBUSY for one; a
     check of `apple_sep` doesn't cover those, and the guards can't know of them before the sleep.) Not
     built yet.

**2026-12-16, 11:45: upstream answered the no-driver row with a pull request that needs a row from this Mac.
Read the block of 12-15 below after it.**

- **A comment of ours that this notebook didn't write.** Corey spoke to the Claude session of their dotfiles
  repository by mistake on 12-16's morning and OK'd a comment there ("yes, post it"):
  https://github.com/aurora-silicon/linux/issues/5923#issuecomment-7766927628. It is a table of the rows
  with `apple_sep` bound (the lab's headless 10-core J316s wakes 3/3; pomeranceu's 10-core J314s with the
  panel resets on their own build; lukasesch's and this 8-core J314s wake on aurora14) and asks ssppkenny,
  whose J316s is a 10-core with the panel on OS firmware 13.5, for one deep sleep with the driver loaded on
  the packaged kernel. Checked against the thread on 12-16: its rows are what the reports say, it carries no
  attribution and no name of this Mac. No new test of ours is in it. Nothing else of that session touches
  this project (its pull request is to the dotfiles repository, about pacman holds, and stays there).
- **Upstream since our post of 12-15** (RESEARCH.md, 12-16):
  - **aurora-silicon/linux#6454** (RyanTheTide, open, head be6a2431c680): `.require_enclave = true` on the
    T6000 profile, citing our run and lukasesch's. Its readiness check wants a hardware row at that head.
  - **#6362 merged** (12-15): the camera's DART window. No package has it yet (edge is still aurora14).
  - **#6332** ready for review, with the lab's A/B: 14 EDAC source-19 lines in three sleeps without it, none with.
  - **pomeranceu's 10-core J314s still resets** with the driver bound, on `main` be70997f with #6095: the
    commit reaches its last step, the wake handler never writes. Open, and not ours to reproduce: this is
    the 8-core.
- **Last night on aurora14:** 18.2 h, 98% to 98%, **94 mW** (`valid=yes`), woken by the lid alone. Six lid
  closes on the packaged kernel so far, six wakes.
- **Next, in this order:**
  1. **Done, 13:14 and 13:19 (the block above).** #6454's row; Corey, 12-16: "yes, build it and let's run the #6454 test". Two boots of a kernel
     built at be6a2431: once without the driver, where a deep-sleep request should fail with ENODEV and the
     driver's "refused: apple_sep is not bound" line, and no reset; once with it, one wake. What it needs:
     - **The kernel, built here.** The pull request's CI compiles and publishes no package, so it is a local
       build as `s2rmn` was (`~/.local/share/sleep-drain/pr6454-20261216/`, 7.3.0-s2r6454, on a bundle of its
       own device trees).
     - **An entry without the driver for a test kernel.** `test-kernel` has none (`sleep-drain-safe boot
       --no-sep` is the regular kernel's). Two ways to it, three restarts either way:
       - *a safe no-driver entry*, and `no-sep-row go` in it as on 12-15 (it takes any kernel in such a boot
         and records its release): the driver-bound boot first, which selects it, and `ref-loader restore`
         from the safe boot afterwards, which works there. The disk is read-only if the guard fails and the
         Mac resets, and the run is 12-15's procedure with the kernel changed and the loader's bundle with it
         (12-15 ran on the packaged bundle; this kernel runs on one with its own device trees). Corey types
         two commands in it.
       - *a plain no-driver entry*, and the request through `direct/sleep-test`: Claude runs both boots,
         Corey restarts and types the disk's password and nothing else. If the guard fails, the reset is an
         unclean shutdown of a writable disk.
       **Chosen: the plain one**, for what `direct/` was made for (Corey, 11-30: "can we get it so you can
       run the tests directly?"), with the unclean shutdown as the cost, said to Corey before the run, as for
       every direct trial. The entry is `test-kernel install --nosep`'s, the request `sleep-test nosep`. If
       upstream wants 12-15's procedure repeated, the safe way is still there to build.
       **Three restarts only if every request returns.** A reset in either trial starts the regular kernel
       by itself (the one-shot selection is used up) through the test bundle: then `sleep-test restore` from
       that boot, or the trial that is left armed by name (`sleep-test arm s2r6454 --no-sep` for the no-driver
       boot, `sleep-test arm s2r6454` for the driver-bound one: without a name `arm` takes `s2rpr` in a regular
       boot), and one restart more to be on the stock bundle. The row
       names both inputs: the kernel's release and commit, and the bundle (its sha256, the second stage and
       whose device trees).
     Look at the pull request again before the run: a row from somebody else, or a merge, makes it unnecessary.
  2. The camera after a deep sleep, once an edge kernel carries #6362.
  3. The matching control for the no-driver run (below), only if the thread asks.

**2026-12-15, 12:30: the second day on aurora14. Read this block first, then the one of 12-14 below, which
still describes the setup.**

- **The boot of 12-14 13:48 so far:** four lid closes on battery, four wakes, five commits, `suspend_stats`
  4 and 0. The night: **18.3 h, 74% to 72%, 1049 mWh, 57 mW** (`valid=yes`; a charger came within the same wake as
  the lid, which of the two first isn't recorded: `results/edge-20261215/night-wake.txt`). One night scatters (54 to 154 mW on the
  test builds), so that is "like those builds", not "lower"; the multi-day rows (119 and 90 mW) are the
  firmer ones. The fourth sleep had a charger plugged in while asleep: a dark wake ("woken for a port with
  the lid closed"), back into deep sleep, then the lid (`results/edge-20261215/dark-wake-on-charger.txt`).
  The coulomb counter hardly moves in a deep sleep (as on 12-01): compare deep sleeps by `avg_mw`, over
  hours, and read the wake's kernel lines for a charger (RESEARCH.md, 12-15).
- **The camera doesn't work after a deep sleep.** First use in this boot, after the four
  sleeps: `VIDIOC_STREAMON` fails with "No such device", the ISP's DART logs translation faults with code
  0x800 (`results/edge-20261215/camera-after-deep.txt`). That is aurora-silicon/linux#6362's fault (opened
  12-15, RyanTheTide: `isp_dart0` on T600x lacks its `dapf` window, so the address filter isn't put back
  after a deep sleep), shown there on a J316s with firmware 27.2, where a cold boot has a working camera;
  it asks for a second T600x board. **Corey uses this Mac for Teams.** Until a kernel with the fix is in:
  restart before a meeting that needs the camera, don't close the lid in between, and check it first
  (`v4l2-ctl -d /dev/video0 --stream-mmap --stream-count=10 --stream-to=/dev/null`: a row of `<` is ten
  frames). **Seen on this Mac the same afternoon** (`results/edge-20261215/camera-cold-boot.txt`): a boot that had
  one deep sleep (8 minutes, the lid) failed the capture the same way; the next boot, with no sleep, ran
  the camera through a Teams meeting and gave ten frames afterwards. So: works after a cold boot, gone
  after the first deep sleep, back with a restart. A lid close on a meeting day costs a restart;
  `MemorySleepMode=s2idle` in a `sleep.conf.d` drop-in would avoid that (offered to Corey, not set), at
  two costs: s2idle's drain, and `off-after`, which stands down only for deep sleep and is switched on
  here (25 minutes): with s2idle a lid closed on battery for that long ends in a power-off, session lost.
  `sleep-drain-nights` shows it; `pkexec /usr/local/bin/sleep-drain-nights off` for a day on which the
  session has to last, and `... on 25` again afterwards: `off` outlasts a restart, and without it an
  s2idle sleep on battery runs on at about 1.9 W.
- **Posted on 12-15 in the afternoon, with Corey's OK:** the camera failure as a second board's baseline on
  aurora-silicon/linux#6362 (issuecomment-7737259150), with its limits (two boots, the fix untested).
- **Posted on 12-15, both with Corey's OK:** this Mac's row and the November reading of the enclave's
  power word on aurora-silicon/linux#5923 (issuecomment-7732784724), and the deep-sleep numbers on our own
  omacom/linux-aurora#290 (issuecomment-7732785313). The texts are in the scratch directory's
  `drafts-20261215/`. #290 gets closed when aurora14 or later reaches the stable channel.
- **Upstream, read 12-15** (`main` at f8c41a02):
  - A 10-core J314s (system firmware 27.0, Fedora, `main` at f690d87, aura b21) **still resets in its first
    deep sleep with `apple_sep` bound** read-only: pomeranceu on #3534, 12-14. So a bound driver isn't the
    whole condition. Ours is the 8-core on 26.6.2 with the driver writable; lukasesch's 8-core on 27.0 wakes
    with it read-only. Which difference matters is open.
  - #5923 is labelled `needs-hw-row` and kept open for a packaged-edge check of #6095 on a J316s and for a
    panel-present J314s or J316s row (firmware 13.5 and 27.2). Ours is that row on aurora14, which predates
    #6095 (merged 12-15: firmware 27.2's display coprocessors through a deep sleep). Repeat it when edge
    carries #6095.
  - #6147 (merged) brought T6001 (M1 Max) deep sleep, opt-in, and `require_enclave`: `-ENODEV` before the
    commit where no enclave driver registered. T6000 doesn't set it; our post says that setting it would
    turn the no-driver resets into refused sleeps.
  - #6332 (draft) is for the `event-log source 19` lines; here they followed only the first wake (19 lines
    over four minutes), not the other three. omarchy-mac-pkgs#312 is still open. The channels are
    unchanged (edge aurora14, `rc` and stable aurora11).
- **`omarchy-mac` stays off this Mac for now** (Corey asked on 12-14). It is Omarchy's Mac platform package
  (about 100 files: Touch ID services, Wi-Fi and notch settings, the speaker selector), it would have to
  come from edge (0.2.14; aurora14 conflicts with anything below 0.2.13-5), and on M1 it doesn't load the
  enclave driver, which deep sleep needs here and `aurora-touchid`'s unit loads today. Look again when #312
  is merged and has reached this Mac's channel: install it with the opt-in that keeps the driver loaded
  (`/etc/omarchy-mac/m1-pro-deep-sleep`), and check that `apple_sep` is bound before the first lid close.
- **Next, each needing Corey (restarts, or an OK to post):**
  1. **Done on 12-15, 15:30: the deep-sleep request ended in a reset, as the others report; the words read
     `0x1f0000ff` (actual f) and `0x4` before it** (RESEARCH.md, 12-15; `results/nosep-20261215/`). Not
     isolated: the run differs from aurora14's wakes in the safe boot, the direct write and the alarm as
     well as in the driver. The matching control, if upstream asks for it: a plain safe boot (the driver loaded, its
     store writable: `--sep-ro`'s words mean nothing to aurora14's driver) and the same request, a direct
     write of `mem` with the alarm and the lid open, by a procedure that accepts a bound driver, which
     `no-sep-row` as it stands doesn't. What follows is how the run was
     made, for a repeat. Posted the same afternoon with Corey's OK, as a follow-up on #5923
     (https://github.com/aurora-silicon/linux/issues/5923#issuecomment-7739453565): the readings, the reset, what the run doesn't isolate, the control offered
     on request, and that `require_enclave` is T6001's only. Nobody had answered by then: look at the
     thread before the next step here. The older tar of 11-27 is still on the boot
     partition: `collect` kept it, since one of its files differs from the copy already in the log.
     **The row our #5923 post offers, OK'd by Corey on 12-15 ("yes to both, go ahead"); built as
     `no-sep-row`.** A boot of aurora14 with `apple_sep` kept out, both words read (the SEP's power word
     0x28e580c00 and `sep-pg` 0x28e0cc200, with `sep-words`: the second is outside pmgr-peek's windows),
     then one deep sleep, which is expected to reset the Mac. The steps:
     - regular boot: `pkexec /usr/local/bin/sleep-drain-safe boot --no-sep` (it builds the safe initramfs
       for the running kernel, so aurora14's), then Corey restarts;
     - in the safe boot, Corey: `pkexec /home/corey/src/sleep-drain/no-sep-row go` (`check` first shows
       what holds). It saves to the boot partition before the sleep. **The lid stays open from the restart
       until that command has run:** that boot's sleep targets aren't masked (sleep-drain-safe has no such
       entry for the regular kernel, and one more entry there wasn't built for a single run), so a lid
       close before `go` has saved is the same sleep with nothing recorded: harmless to the disk, the run
       made again. `go` itself runs under systemd-inhibit (lid switch, sleep, idle).
       The same goes for an idle suspend, as for `ref-sleep`'s boots: none is set up on this desktop today
       (no hypridle runs, and every sleep in the log since 12-10 began with the lid), but one that is
       switched on later is switched off for that session before the restart, and `go` is run soon after
       the login;
     - after the reset the Mac starts the regular boot by itself (the selection was for one boot): the
       disk's password, then `pkexec /usr/local/bin/sleep-drain-safe collect`, and the run is under
       `/var/log/sleep-drain/safe-saved-<time>/run/no-sep-row/nosep-<time>/` (one copy per save: the run's
       directory is kept out of `/var/log/sleep-drain`, whose new entries each save sweeps up, and two
       saves of a directory that grew would leave the second tar uncollected). An older tar of 11-27 is still waiting on the boot
       partition and comes in with the same `collect`.
     - if the write of `mem` returns instead, the script says which of three it was and saves again:
       WOKE only with the sleep driver's "back from sleep, boot object resumes N -> M" line after its
       mark (then this 8-core unit on system firmware 26.6.2 doesn't reset without the driver), REFUSED
       if the write failed, UNCONFIRMED if it returned 0 with no such line.
     The same words with the driver loaded, on aurora14 (12-15 14:54, regular boot, no sleep yet):
     0x1000030f (actual 0) and 0x4, as on 11-23 (`results/edge-20261215/sep-words-driver-loaded.txt`).
  2. A row for #6362, as a matched pair: the same kernel, the same aura and the same device-tree source in
     both, differing only in #6362's hunk (the `dapf` window and `reg-names` on `iommu@3860e8000`). **Not on
     aurora14's kernel:** its `apple-dart` maps a named `dapf` window only for the T8020 kind of DART, and
     the camera's is the T6000 kind (`apple-dart.c`, the probe; upstream's has both kinds), so the hunk
     would change nothing there and a failure would say nothing about the fix. So a kernel from upstream
     `main` at #6362's parent or later for both arms (a CI build through `test-kernel`, or the first edge
     package that has the driver side), two device trees from that one source, with and without the hunk,
     each in a bundle (`ref-loader build`). On each: a capture after the cold boot, a deep sleep, a capture
     after it. Or, with no test of ours: when an edge kernel carries #6362, the capture after a deep sleep
     on it. Until then the camera stays as it is on this Mac.
  3. #5759's row, if Corey has a USB-C hub and display at hand.
  4. The fingerprint refusals, not looked into; `s2rhd` on `/boot`, to remove once nothing needs it.

**2026-12-14, 14:00: the everyday kernel is Omarchy's own again, the edge channel's, with deep sleep by default.
This block replaces the 12-10 arrangement below (no `arm` before a restart, no bundle of ours, `s2rhd` retired).**

- **Upstream.** The T6000 driver is in aurora-silicon/linux `main` (#3534, 12-08), deep sleep is its default
  on this model, and #5380 (Ante042, merged 12-10, commit 75397c07) lowers ATC3_USB at the commit: the same
  stall we recorded on 12-08 (the HDMI path's PHY at its first register access) and the eighth form's
  change, except that it leaves the raise to genpd's resync at `resume_noirq`, after both parents. Omarchy's
  **edge** channel ships it: `linux-aurora 7.3.0.aurora14` (built 12-12) with `aura 1.0.0b20.r140`. `rc`
  (this Mac's channel) and stable are still on aurora11 and aura b18.
- **This Mac.** Five packages from edge, by `pacman -U` on 12-14, 13:45 (`results/edge-20261214/packages.txt`):
  `linux-aurora`, `linux-aurora-headers`, `aura`, and `alsa-ucm-conf-aurora` and `aurora-audio`, which the
  kernel's package conflicts with below aurora5. Everything else stays on `rc`; the whole channel would
  also swap the desktop for `omarchy-dev` and Mesa for 27.0-devel. pacman leaves the five alone until `rc`
  passes them. The way back: the five older packages are in `/var/cache/pacman/pkg`. This Mac has no
  `omarchy-mac` package (Omarchy's Mac add-on; `pacman -Q omarchy-mac`: not found), so the kernel's sixth
  conflict, `omarchy-mac<0.2.13-5`, didn't apply. A Mac that has it needs 0.2.13-5 or later from edge as
  well: `rc` has 0.2.13-4.
- **The loader** is the packages' own (`ref-loader verify-recipe`: match, c8e2c27b). The stock kept on 12-10
  (964186ec, aura b18) is archived as `/var/lib/sleep-drain/ref-loader/old-stock-964186ec.bin` and both
  records moved to `retired-20261214/` there: `ref-loader restore` and `sleep-test restore` now refuse,
  as they should. `s2rhd` is still on `/boot` (kernel and GRUB entries) but its bundle isn't live, so
  `sleep-test arm` refuses; to boot it again its bundle goes back first, from the regular boot, with the
  full command of the 12-10 block below (`pkexec /usr/local/bin/ref-loader install --recovery-checked
  /home/corey/.local/share/sleep-drain/hd-20261207/boot.bin.aura-b20`). `s2rdw` was removed for room (60 MB were free; its package
  is in the scratch directory's `dw-20261203/`). `install.sh` ran on aurora14.
- **First boot and first sleep (13:48, 13:53).** `deep sleep is the default: boot object resumes 0`;
  `apple_sep` bound, its store writable (`/etc/modprobe.d/apple-sep.conf`, `xart_guard=0`); a lid close of
  68 s on battery came back in the same boot (`back from sleep, boot object resumes 0 -> 1`, wake source
  `SMC.OutboxNotEmpty`; `results/edge-20261214/first-deep-sleep.txt`). As in others' reports on this model:
  three "Unable to change power state from D3hot to D0" lines (Wi-Fi, Bluetooth, SD), all three back, and
  `event-log source 19` EDAC lines for some seconds after the wake.
- **The speakers** work from a cold boot with our drop-in ("Speaker Volume Unlock selected by the
  administrator"), and come back unlocked after the sleep. Omarchy's own answer to the gate is in
  `omarchy-mac` since 0.2.13-5 (`speakersafetyd.service.d/60-omarchy-mac-speaker-interface.conf`, which runs
  `/usr/lib/omarchy-mac/speaker-protection-select`; seen in edge's 0.2.14-1). This Mac doesn't have that
  package, so our drop-in stands in for it and stays; nothing to report upstream.
- **The fingerprint sensor refuses in this boot before any sleep** ("matching unavailable this boot ...
  template state is unproven", "sbio: restore ... outcome Failed"), and the same line is in the boots of
  12-10 on aurora11 and on `s2rhd`. That shows the refusal can come before any sleep; whether the ones
  noted after deep sleeps had that cause or another is open. Not looked into.
- **`omarchy-wifi-resume-fix.service` fails after every wake** with 203/EXEC (its program isn't installed;
  11 times in the `s2rhd` boot too). Omarchy's leftover, harmless: Wi-Fi comes back by itself.
- **What holds T6000 deep sleep back for others** (read 12-14): a reset on entry where `apple_sep` isn't
  bound (aurora-silicon/linux#5923, four machines, J314s and J316s; Omarchy's answer is
  omacom/omarchy-mac-pkgs#312, open: s2idle unless the driver is bound, with a read-only load as opt-in);
  a USB-C display through a deep sleep (linux#5638; the draft #5759 refuses such a sleep on J314s with
  firmware 13.5 and asks for a hardware row on exactly this model); firmware 27.2's display coprocessor
  (#6095, draft; this Mac has system firmware 26.6.2).
- **What we can add, each post with Corey's OK and without AI attribution:** (1) a row for this Mac on
  aurora14: system firmware 26.6.2, driver bound and writable, the counts below; (2) the numbers on our own
  omacom/linux-aurora#290 (s2idle at about 1.9 W): 119 mW over 42.1 h and 90 mW over 66.1 h in deep sleep
  on `s2rhd`; (3) #5759's row, if Corey has a USB-C hub and display at hand; (4) our November runs around
  the enclave's power gate without the driver (the ninth and tenth runs), reread first, for #5923.
- **Everyday use from here:** nothing to arm. A disk-password prompt where the session should be is still
  a hung or reset sleep: `journalctl -b -1`, and this kernel leaves no record of ours (no marks, no notes).
  After an Omarchy update: `ref-loader verify-recipe` and `pacman -Q` of the five. If the kernel changed,
  `install.sh` runs **after the restart into the new kernel**, not before: it builds the modules for
  `uname -r`.

**2026-12-10, 13:05: the test kernel is the everyday kernel from now on, at Corey's wish.** Asked whether
more sessions are worth it, Corey chose: "maybe we should run the test kernel instead and I use the computer
like normal with that and if something breaks, _then_ we spring into action?" Read this block first.
- **What runs:** `s2rhd` as 7f7c6a22 (the seventh form: the marks and records, **no ATC3_USB write**, what
  upstream's driver does today), through our bundle (9886c033), which went back at 13:00 over the update's
  stock loader. The kept stock was the pre-update one and `ref-loader` refused it: it is archived as
  `/var/lib/sleep-drain/ref-loader/old-stock-fea612dd.bin`, and today's stock (964186ec) is
  `boot.bin.stock`. A lid close is a deep sleep; `off-after` and `sleep-guard` stand down there.
- **Every restart lands on the regular kernel unless `s2rhd` is selected first**:
  `pkexec /usr/local/lib/sleep-drain/sleep-test arm s2rhd` (no password; Corey has the command). An Omarchy
  update that runs `update-m1n1` puts the stock loader back: then `arm` refuses until the bundle is
  installed again, as root from the regular boot: `pkexec /usr/local/bin/ref-loader install
  --recovery-checked /home/corey/.local/share/sleep-drain/hd-20261207/boot.bin.aura-b20` (`install.sh`
  puts `ref-loader` there; full paths, since pkexec doesn't start in the repo). If it refuses because
  the kept stock is older than the packages' stock, archive `boot.bin.stock` and remove its record first, as
  on 12-10 (the command is in that day's transcript and in `ref-loader`'s own message).
- **At the start of a session in such a boot:** `uname -r`; the sleeps since boot (`sleep-drain-report`, the
  journal's "back from sleep" lines and each wake's "local debug" lines); save `dark-crumbs names` and `syms`
  and the notes to the scratch directory early, since a hang's record needs that boot's names.
- **If Corey reports a restart they didn't ask for** (the disk password instead of their session): that boot
  is the regular kernel. `sleep-test notes`, `dark-crumbs decode` with the last saved names; `journalctl -b -1`
  for the last sleep. Record 0x71, mark 0x30 again: that day is a day on which the hang shows, **seen on the
  seventh form** (it says nothing yet about the ninth). Then, in order: (a) from that regular boot, the
  session's step 1 below (the installer with `main` checked out: the ninth form, the helper with `atc3`,
  `s2rhd` selected); (b) its step 2, boot A with `atc3 0`, which has to hang too before anything is compared
  (the control on the build under test); (c) only after a hang in A, step 4's alternation of B and A. No
  hang in A within 16: the bad state didn't outlast the reinstall, write that down and go back to everyday
  use on the ninth form with `atc3 0` written at each boot.
- **What a hang means depends on the boot it happened in, so each everyday boot's `status` is saved**
  (`status-bootN.txt`: `uname -v`'s build number is in the journal's first line, #14 for the seventh form;
  the helper's `atc3:` line says the switch, or that the kernel has none). After a hang, read that boot's
  file first: the seventh form, or the ninth with the switch N: a hang without the write, and on the ninth
  it already is boot A's hang, so (c) follows with no reinstall. The ninth with the switch Y: a hang with
  the write on, which alone says the write doesn't prevent it. A boot whose switch wasn't saved before its
  first sleep counts for neither.
- When Omarchy ships a kernel with `apple,t6000-sleep`: the regular kernel is the everyday one again;
  compare its sleeps with these. **Look before restoring:** `ref-loader status` first. If the update already wrote its own stock loader (the live file is "neither the recorded stock nor
  the recorded bundle", and `ref-loader verify-recipe` matches it), there is nothing to restore, and
  `sleep-test restore` must not run: it would put the older kept copy over the new stock. Archive the kept
  copy and its record instead. If the live file is still our bundle, compare before writing anything: the
  sha256 `ref-loader verify-recipe` prints for "rebuilt from the installed inputs" against the kept stock's
  (`ref-loader status`'s `boot.bin.stock` line). The same: `pkexec /usr/local/lib/sleep-drain/sleep-test
  restore`, then `verify-recipe` once more, which must say "match". Different (the packages changed since
  the stock was kept): don't restore the kept copy; `pkexec /usr/sbin/update-m1n1` writes the packages' own
  stock over the bundle, `verify-recipe` must then say "match", and the stale kept copy and its record are
  archived as on 12-10.
- **Boot 20 (12-10, 12:54) is the first everyday boot**; names, syms, status and notes are in the scratch
  directory (`*-boot20*`; the row still holds boot 16's record, `65 f1 30 ff ff`, and the notes' count starts
  from 0x10 until this boot's first sleep).
- **The built-in speakers on `s2rhd` need a root selection first** (fixed here 12-10, 13:20). The head's
  `macaudio` (aurora-silicon/linux ea865dc5, in `main` too) lets `speakersafetyd` take the volume lock only
  after a CAP_SYS_ADMIN write of "Speaker Volume Unlock" to the card's "Speaker Protection Interface" control
  in that boot; without it the daemon gets EPERM and panics at start ("Could not lock elem Speaker Volume
  Unlock"; the kernel: "refused: not selected"), nine times, in every `s2rhd` boot up to boot 20. The
  drop-in `speakersafetyd-select.conf` (installed by hand as
  `/etc/systemd/system/speakersafetyd.service.d/60-select-volume-unlock.conf`; not by `install.sh`; after copying it, as root: `systemctl
  daemon-reload`, `systemctl reset-failed speakersafetyd.service` (the unit is at its start limit by then)
  and `systemctl restart speakersafetyd.service`) makes that write before the daemon starts. With it: "Speaker Volume Unlock selected by the administrator",
  "Speaker volumes unlocked", the daemon stays up, and a test tone ran through the speaker chain (the
  daemon's "Sample rate: 48000", as on the regular kernel). Not yet seen: that it holds from a cold boot
  (look at the next restart), and Corey hearing it. The speaker sink was in PipeWire all along (the
  convolver, under Filters): what failed was the lock, not the graph. Omarchy will meet the same gate when
  it ships this driver, unless its packages select the daemon or move this model to `speakerguardd` v2
  (0.1.12 has a J700 profile alone). The camera (`/dev/video0`, the ISP), the microphone source, WiFi and
  Bluetooth are there; none tried in a call.

**2026-12-10, 12:45: after Omarchy's update; where the hang work stands.** The record of that hour; the block
above supersedes its "left that way on purpose".
- **The machine:** Corey ran the update at 12:32 (linux-aurora 7.3.0.aurora11, aura b18, Omarchy 4.6.1) and
  `install.sh` ran on the new kernel at 12:37. aurora11 has no `apple,t6000-sleep`: the regular boot is
  s2idle, with `off-after` on (25 min). The update replaced `/boot/m1n1/boot.bin`: **the live second stage is
  the new stock** (964186ec, which `ref-loader verify-recipe` rebuilds), not our bundle, so `sleep-test arm`
  refuses until `install-direct.sh s2rhd` has run again (it puts the bundle back, keeps the new stock as
  `boot.bin.stock`, and selects `s2rhd`). Left that way on purpose: no run is planned today. On `/boot`:
  7f7c6a22 (the seventh form with the marks) as `s2rhd`, and `s2rdw`.
- **The hang:** located on 12-08 (record 0x71, mark 0x30), 6 of 16 sleeps that day; none in 53 on 12-10 on
  three builds, 7f7c6a22 among them. The ATC3_USB write is untested. The ninth form (c7d86462) is built,
  never run.
- **The next test session** (Corey at the Mac for about 30 min, two restarts, one password):
  1. From the regular boot: `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd` with
     `main` checked out (the canonical package and `package.sha256` are the ninth form's): the ninth form,
     the bundle, the helper with `atc3`, `s2rhd` selected. Restart.
  2. Boot A, the write off: `pkexec /usr/local/lib/sleep-drain/sleep-test atc3 0` before the first sleep (no
     password), names, syms, status, notes, then `go 30` 20 s apart, 16 at least, the notes after each.
  3. No hang in A: the day is like 12-10. In the same boot, no restart: `pkexec
     /usr/local/lib/sleep-drain/sleep-test atc3 1` and four more `go 30`, to see the ninth form's own line
     ("raised after both parents: wait 0, word 0x3ff" is what's expected), and stop: nothing to compare.
  4. A hang in A (record 0x71, mark 0x30 expected): that day is the day. The hang's restart comes up on the
     regular kernel (the installer's selection was boot A's, once): read the record there, then alternate
     fresh boots, B (default, the write on) and A, 16 sleeps or the first hang each, at least two of each.
     **Before every one of those restarts: `pkexec /usr/local/lib/sleep-drain/sleep-test arm s2rhd`** (from
     the regular boot after a hang, from the test boot after a clean run), and in the new boot check
     `uname -r` reads `7.3.0-s2rhd` before anything else. Only then say what the write does.
- Also open: what was different on 12-08 (asked Corey 12-10); `s2rmn` (what ships) untested; the report
  upstream (the device, the phase, the access, both days' counts) needs Corey's OK and is better with step
  4's answer; the older items at the end of the block of 12-08 15:00.

**2026-12-08, 15:55: boot 16 named the access; the eighth form tries a fix** (RESEARCH.md, "Boot 16"). Four
sleeps woke, the fifth hung with record 0x71, mark 0x30: `1303000000.phy`'s resume at its first access to the
pipehandler block, all three power words on. The sleep driver lowers ATC0-2_USB for a deep sleep and not
ATC3_USB, over parents it does lower. The eighth form adds ATC3_USB to that table (`apple_sleep.atc3_usb=0`:
as before). The blocks below are superseded where they differ. Next, in order:
- Built (package 64d1dfb1), reviewed (one adversarial pass, no blocking problem: PR #188's comment) and
  **installed at 16:03** from the regular boot; `s2rhd` is selected for the next boot. The next step is
  Corey's restart into boot 17. Battery 39%, no charger.
- **Boot 17's result so far (12-10, 10:29):** the eighth form woke 17 of 17: one sleep of 42.1 h on a lid close
  (12-08 16:07 to 12-10 10:13, 38% to 29%, 119 mW by the gauge) and sixteen `go 30`, 20 s apart. Every wake:
  ATC3_USB `0x300` at the wake, `0x3ff` after the restores, the PHY's "resume done". Records in
  `results/hd-20261207/boot17-20261208/`. Not written up in RESEARCH.md yet. Open on PR #188: Pullfrog's P1
  (the wake raises ATC3_USB before ATC3_COMMON is back and doesn't check the poll) and its note on the test's
  "read only" count.
- **The control in boot 17 didn't hang (12-10, 10:31 to 10:40):** `atc3_usb=0` written at 10:31, then ten
  `go 30` (`c1` to `c10`), all woke; each wake's line says "lowered for this sleep: 0" and ATC3_USB reads
  `0x3ff` at the wake over parents at `0x300` (on 12-08 it read `0x2ff`: bit 8, "was power-gated", is set
  now and stays). So this boot doesn't hang with or without the write, 27 of 27. Either the earlier off/on
  cycles of this boot changed the block for the rest of it, or boot 17 differs from boots 13 to 16 in
  something else (battery 26-29%, the 42 h sleep, the day), or the rate of 12-08 was that day's. **The fix
  isn't shown by this boot.** Next: a fresh `s2rhd` boot with `atc3_usb=0` written before its first sleep
  (password), then `go 30` until one hangs (12 at least); if one does, the same in a fresh boot with the
  default, as many. Then Pullfrog's two points on #188.
- **Boot 18 (12-10, 10:55; the eighth form, `atc3_usb=0` written at 10:58 before its first sleep): ten
  `go 30`, all woke**, ATC3_USB `0x2ff` at each wake over parents at `0x300`, as on 12-08
  (`results/hd-20261207/boot18-20261210/`). So on 12-10 nothing hangs: 17 of 17 with the write, 20 of 20
  without it (ten after this boot's cycles, ten in a boot that never cycled the block); on 12-08, 6 of 16
  sleeps hung (fifth to seventh forms). **The write isn't shown to be a fix, and what differs between the
  two days isn't known** (the kernel logs of boot 16 and boot 18 show nothing; battery 44-93% then, 20-29%
  now; the 42 h sleep in between; the image is #15, not #14). Not written up in RESEARCH.md yet.
- **12-10, 11:25: 7f7c6a22 is installed again** (from the regular boot, `main` checked out for the
  installer's hash check; the image on `/boot` has no "lowered for this sleep" string) and `s2rhd` is
  selected. The eighth form's package is `...pkg.tar.zst.v8a` in the scratch directory; the canonical name
  holds 7f7c6a22 now, while this branch's `package.sha256` names 64d1dfb1: copy `.v8a` back before
  installing the eighth form again. The charger is in (27% at 11:24); boot 19 starts at about 45-50%, charger out.
- **The ninth form is built (12-10, 12:22, package c7d86462), not installed**: ATC3_USB raised after both
  parents, the wait's result in the wake's line (Pullfrog on #188). The packages in the scratch directory:
  the canonical name and `.v9a` are c7d86462 (what this branch's `package.sha256` names), `.v8a` is
  64d1dfb1, `.v7d` is 7f7c6a22 (**the one on `/boot`**). The installer takes the canonical file and the
  checkout's hash: to install another, copy it over the canonical name and check out a commit whose
  `package.sha256` names it (`main` before #188 for 7f7c6a22).
  For its next build (Pullfrog's note on the ninth form, not built now): sample ATC3_USB_AON and ATC3_COMMON
  right before the child's write and put them in the wake's line, so that a wake where a parent stayed
  down reads differently from one where the child didn't follow with both up (today the line has the three
  words after the write and the restore's count of words that didn't follow).
- **Boot 19 (12-10, 12:02; 7f7c6a22 again, kernel #14, the marks on; charger out, 86 to 84%): sixteen
  `go 30`, 20 s apart, all woke**, each with `0x2ff 0x300 0x300` at the wake and the PHY's "resume done"
  (`results/hd-20261207/boot19-20261210/`). So the build that hung 4 times in 10 on 12-08 wakes 16 of 16
  on 12-10 at a battery level inside 12-08's range: not the image, not the battery level. 12-10 in all: 53
  deep sleeps, none hung (17 with the ATC3_USB write, 36 without). The journals show nothing attached on
  either day (no external display's hotplug, no USB device). **What made 12-08 different isn't known**, and
  the write can't be tested until the hang shows again. Installed now: 7f7c6a22; nothing selected.
- What happens next (decided 12-10, 12:20): no more runs to reproduce it today. (1) Ask Corey what was
  different on 12-08 (place, anything in the HDMI or SD slot, the Power-Z meter and charger of that
  morning). (2) Done: the ninth form, above; it gets installed on the day a hang shows, to test against. (3) Corey's Omarchy update (34 packages; told 12-10 to go ahead, from the regular boot):
  linux-aurora 7.3.0.aurora11 (built 12-06) has `apple-sleep` for t8103, t8122, t8132, t8140, t8142,
  t6041 and t6050 and **not for t6000**, so this Mac stays on s2idle with it; aura b17 to b18 probably
  replaces `/boot/m1n1/boot.bin`: after the update, `install-direct.sh` again for the bundle (password),
  and `install.sh` on the new kernel. (4) A build with the marks stays the test kernel for ordinary sleeps: the
  next hang, whenever it comes, leaves record 0x71, and that day is the day to alternate fresh boots with
  and without the write.
(The paragraph below is the plan as it stood before boot 19.)
- Next: reproduce first. The build that hung in boot 16 (7f7c6a22, kept as
  `linux-s2rhd-7.3.0-s2rhd.pkg.tar.zst.v7d` in the scratch directory; `main`'s `package.sha256` names it)
  installed again from the regular boot, the battery charged to about 45-50% and the charger out, then
  `go 30` 20 s apart, 16 at least. A hang: the same battery level with the eighth form and its default, then
  with `atc3_usb=0`. No hang: the day's conditions, not the image; then vary the battery level and the time
  after a hard reset before spending more on the write.
- **Boot 17:** `journalctl -b -k | grep "leaves marks"`; `names`, `syms`, `status`, notes; one `go 30`: the
  wake's line must say "lowered for this sleep: 1" and ATC3_USB must read off at the wake (0x?00) and on
  after the restores; the PHY's "resume done" line must be there. Then sleeps 20 s apart, the notes saved
  after each (`run16.sh` in the scratch directory does one run; copy it per boot). The failure rate so far is
  4 of 10, so 10 passes in a row would be about 1 in 160 by chance and 16 about 1 in 3500: run at least 12.
- A hang with the fix: `notes`, `decode`. The same mark: the transition isn't it (or isn't enough); look at
  what the three other ports get that this one doesn't (their controller's reset, the DART). Another mark or
  device: a new failure, maybe the fix's own.
- No hang in 12 or more: the control, in the same build: `apple_sleep.atc3_usb=0` (a write to
  `/sys/module/apple_sleep/parameters/atc3_usb` as root: Corey's password, or the command line) and the same
  runs until one hangs. Then, with Corey's OK, the report upstream: the device, the phase, the access, the
  table, the one-line change and both counts (no AI attribution, no serials).

**2026-12-08, 15:25: boot 15 found the seventh form's marks off on this Mac; the module is rebuilt with them
on** (RESEARCH.md, "Boot 15"). The marks asked for the driver's `dp_only` flag, which `1303000000.phy` doesn't
have: the first wake's log lacked the PHY's line. Package 7f7c6a22 takes the PHY by its name, adds the USB
side's steps (37 marks), and says "this PHY's resume leaves marks" at its probe. The kernel image is the same;
the module differs, and the installer doesn't touch the kernel it runs under. Boot 15 (654e039d) is up, on
battery at 50%. The block of 15:00 below is superseded where it differs. Next, in order:
- Boot 15 is over: its second `go 30` (15:20:57) hung after its wake and left the row as it was (boot 14's
  record again, or none). One good wake's line: parents 0x300 at the wake, 0x3ff after the first pass,
  ATC3_USB 0x2ff throughout. The Mac is in the regular boot, on battery at 48%.
- **7f7c6a22 is installed** (15:33, from the regular boot; the installed `phy-apple-atc.ko` has the marks' probe
  line) and `s2rhd` is selected for the next boot. The next step is Corey's restart into boot 16.
- **Boot 16:** first `journalctl -b -k | grep "leaves marks"` (no line: stop, the marks are off again);
  `names`, `syms`, `status`, notes; one `go 30` and both "local debug" lines (the PHY's "resume done: mode
  ..." must be there); then up to 12, 20 s apart. The first that doesn't come back: `notes`, `decode`
  (record 0x71: the mark and the words), and "What each outcome means" below. Save the notes after every
  wake (`notes-boot16-after-goN.txt`): boot 15's failure left a row equal to the one before it.

**2026-12-08, 15:00: the hang has a name, and the seventh form is built to say where inside it** (RESEARCH.md,
"Boot 14"). Boot 14, sixth form, plain `go 30`, lid open, no charger: the first woke, the second (18 s after
that wake) hung after its wake; record `62 bf 00 00 0a`: main resume phase, `1303000000.phy` (the HDMI
path's PHY): its callback hadn't returned, or (the same bytes after a restart) a task waited for its
completion with no waiter noted; its resume hadn't completed either way. Under the first reading the PM
core's silent watchdog says that CPU very likely stood in a register access. The PHY's resume rewrites ATC3's block after every deep sleep; the block's own power word
(ATC3_USB) is the one ATC word the sleep driver neither lowers nor restores nor checks, with both parents
lowered behind it: a candidate, not shown. The seventh form (package 654e039d) marks 28 places in that path,
puts the mark and ATC3's three power words in the record (0x71; 0x72 if they couldn't be read), and logs the
words at every wake. **Installed at 15:07** from the regular boot (the image on `/boot` checked against
the package, `s2rhd` selected for the next restart, transcript in `/var/log/sleep-drain/`); the Mac is
still in the regular boot, on battery at 52%, and Corey restarts it. Next, in order:
- **Corey restarts** into `s2rhd` (boot 15). If the Mac instead comes up in the regular kernel, the
  selection was used up: `pkexec /usr/local/lib/sleep-drain/sleep-test arm s2rhd` (no password) and
  another restart.
- In the test boot: `names` and `syms` to `names-boot15.txt` and `syms-boot15.txt`, `status`, the notes. Then
  `go 30` at level 0, again and again, 20 s apart, up to 12. After each that woke: the two "local debug"
  lines from the journal (the power words, the PHY's mode). The first that doesn't come back: `notes`,
  `decode` (record 0x71: the mark and the words).
- **What each outcome means.** A mark at a block's first access with a word not on: power, and the fix to
  try is the sleep driver bringing ATC3_USB back and waiting for it (or the PHY not touching a block it
  can't see powered); that write is a new one and gets its review. All words on and a mark deep in the
  core block: the reset sequence against something else in the block (the crossbar, the display's
  firmware): read that side next. Mark 0x01: the lock, and the watchdog's silence needs another reading.
  Twelve wakes and no hang: the words and modes of twelve good wakes, and the same again in a boot's first
  minute and with the charger under the lid, where it died before.
- Then, with Corey's OK, a report upstream that names the device and the phase, with boot 14's two readings
  unless a 0x71 record has settled them (no AI attribution, no serials), and `s2rmn` for whether `main` does the same.

**2026-12-08, 14:20: the sixth form's first sleep (plain `go 30`, 43 s into boot 13) ended in its own panic**
(RESEARCH.md, "The sixth form's first sleep"): record 0x3f, a wait for `39b028000.pinctrl` after the wake. A
phase that stood, or a timer that came early: that build couldn't say. The build of 14:20 (package
960dae9f) asks a second clock before it panics, names a standing callback first and stamps the phase.
The Mac is in the regular boot. Next, in order:
- **Install it:** `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd` (password), restart.
- In the test boot: `names` and `syms` to `names-boot14.txt` and `syms-boot14.txt`, `status`, the notes; **not
  before the boot is three minutes old**, `go 30` at level 0. Back: the journal for "timer came after" (an
  early timer, now harmless and on record), then two more. Not back: `notes`, `decode` with the boot's files;
  the stamp's bits 4-6 are the phase.
- Then one `go 30` in a boot's first minute on purpose, and only then the low-battery run below.

**2026-12-08, 13:40: three more runs worked (level 2 twice, level 1 once); `s2rhd`'s sixth form is built and
not installed** (RESEARCH.md, "The sixth form" and "Boot 12"). Two of six died today; the level, the radios,
the port, the boot's age and the time awake don't sort them; the battery's level does (52%, 70% died; 79% and
up worked), a lead. Boot 12 (fifth form, level 1) is still up, on battery, Corey draining it. Next, in order:
- **Install the sixth form**, from the regular kernel's boot (the installer won't replace the running
  kernel's image): Corey restarts (nothing is selected: the regular kernel), then
  `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd` (a password prompt; it selects
  `s2rhd` at its end), restart. In that boot: `dark-crumbs names` and `syms` to `names-boot13.txt` and
  `syms-boot13.txt` in `~/.local/share/sleep-drain/hd-20261207/`, `status`, one `go 30` at level 0 (a healthy
  sleep with the new timer in it), then `trace 1` and its dry run.
- **The low-battery run:** at 65% or less, the usual one (lid closed on battery, the charger in after 30 s,
  four minutes untouched, open). A failure: after the restart `notes`, then `dark-crumbs decode --names
  names-boot13.txt --syms syms-boot13.txt` on the 0x6000 row: record 0x3f names the device the PM core was
  waiting for (or, with one device twice, the device whose callback hadn't returned), 0x30 the suspending
  task's function. **No record is inconclusive**, not a finding: the timers' CPUs both dead, the hardware
  watchdog (90 s after a wake) first, a fault, or a write that failed all read the same.
- If runs at 65% or less work three times: the battery isn't it. Then the six-trial routine in one lid close.
- **Then `s2rmn`** as below, and with Corey's OK a report upstream once a record names the place.

**2026-12-08, 12:15: a traced failure: after the charger's dark wake the Mac dies in a main resume phase, last
callback started `1303000000.phy`** (the HDMI path's ATC PHY; RESEARCH.md, "A failure with the trace on"). The
wake's reason and that crumb are two records: the reason is that sleep's wake, the crumb the dark wake's
resume or one after a re-entry called off early. The Mac restarted by itself, no panic mark. `s2rhd` is selected for the next boot. Next, in this order:
- **Level 2, one plug:** in the test boot `dark-crumbs names` and `syms` to files (`names-boot12.txt`,
  `syms-boot12.txt` in `~/.local/share/sleep-drain/hd-20261207/`), `sleep-test trace 2`, one `go 30` (the
  level's dry run, lid open), the notes saved; then Corey: lid closed on battery, the charger in within a
  minute, three minutes untouched, open. The six-trial routine isn't needed: two of three died at the first
  plug. A failure narrows the place to the last callback started or the core's work after it; a run that
  works is a failure not reproduced.
- **Read while that runs:** `atcphy_resume()` and `atcphy_restore_after_pd_off()` for a PHY whose domain
  (`atc3_usb`) or whose consumer's side is still down in a dark wake; what the sleep driver's wake puts back
  for ATC3 (`t6000_aon_commit_off[]` lowers the four `_USB_AON` words and three of the four `_USB` ones).
- **Then `s2rmn`** with the same routine (no trace there: only works or doesn't), and with Corey's OK a
  report upstream: this is the merged code's failure too if `s2rmn` shows it.

**2026-12-08, 10:40: the traced repeat worked; the 09:51 failure is intermittent** (RESEARCH.md, "The same
run again, radios on, traced at level 1"; boot 11, still up, trace at level 1, `names-boot11.txt` and
`syms-boot11.txt` in `~/.local/share/sleep-drain/hd-20261207/`). `s2rmn` is merged (#179) and not installed.
Next, in this order:
- **Six trials in one lid close** (Corey, after 11:40: "I'll do that when that's done"): close on battery;
  plug, 30 s, pull, 30 s, three times; two minutes untouched; open. In this boot if it is still up (older is
  closer to 09:51's), level 1. A failure: `notes` after the restart, `dark-crumbs decode --names
  names-boot11.txt --syms syms-boot11.txt` on the 0x6000 row.
- If six go through: the same with the trace off (09:51 had none; the watchdog then names a stuck callback
  only in the main suspend and resume phases, the other four leave nothing), then on `s2rmn`.
- **Install `s2rmn`** from the regular kernel's boot: `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh
  s2rmn --remove s2rdw` (password; it swaps the bundle, after which `s2rhd` can't be armed without its own
  install). So the `s2rhd` runs come first.
- **Omarchy** (read 12-08, `~/.local/share/sleep-drain/mn-20261208/notes-omarchy-intake.txt`): linux-aurora is
  aurora-silicon `main` at an intake commit plus `carry.toml`'s PRs. The open draft intake
  (omacom/linux-aurora#604, to `main` 5a097faf of 12-07) is 576 commits short of #3534's merge: the sleep
  driver's T6000 fix comes with the intake after it. `main`'s own J314s tree has the sleep node enabled.

**2026-12-08, 10:15: the closed-lid charger run on the fifth form ended with the Mac unresponsive**
(RESEARCH.md, "A closed-lid charger run on the fifth form"): the sleep was entered, one wake came back
(whose, the records don't say), and no sleep after it started; no record, nothing traced, radios on (11:22's
pass on 12-07 had them blocked). Next, in this order:
- **The same run traced at level 1 on `s2rhd`** (selected for the next boot): in the test boot first
  `direct/dark-crumbs names` and `syms` to files, `sleep-test trace 1`, the notes row saved; then Corey's
  lid close on battery, the charger after 30 s. After the restart: `notes`, `dark-crumbs decode --names
  --syms`. **This morning Corey found it unresponsive and held the power button**, within the watchdog's
  60 s, so a hang and a panic without a record aren't separated: in the
  traced run the Mac is left dark for two full minutes after the charger before the power button, so that
  the watchdog's record (0x38 to 0x3d: the device and where its task waits) gets written. A panic restarts
  the Mac by itself (12-04's and 12-07's did); still dark after the two minutes, the button.
- **Then one variable at a time:** the same untraced with `radios-off` back
  (`pkexec /usr/local/bin/sleep-drain-radios off`), if the trace names a radio's callback.
- **`s2rmn`** (the block below's second item): the build runs from
  `~/.local/share/sleep-drain/mn-20261208/build.sh` (a restart only pauses it); the branch
  `build/main-1208-s2rmn` has the helper's and the installer's change, uncommitted; still to do: the bundle,
  `results/mn-20261208/`, the PR. The charger run on it is the one that says what ships.
- A post about the charger failure upstream needs Corey's OK, and a record that names where it dies first.

**2026-12-08, morning: a night at 85 mW on the fifth form; upstream merged the PR with the gpio fix in it**
(RESEARCH.md, "A night on the fifth form at 85 mW"). aurora-silicon/linux#3534 is merged (1c3d01e8, head
7ff5094b; the fix is 982105862). Next, in this order:
- **The charger under a closed lid** on the fifth form (asked of Corey this morning: close on battery, 30 s,
  plug in, a minute, unplug, 30 s, open).
- **A build of upstream's `main` without our patch**, as a kernel of its own name beside `s2rhd` (a change
  to `direct/sleep-test`'s list and to `install-direct.sh`; a bundle from that build's device trees): what
  will ship, on this Mac. Lid open, lid closed, the charger, a night. `pm_test` platform and the read of
  `/dev/hwrng` after it first: the check that costs nothing.
- **Omarchy:** which linux-aurora release picks up the merge, and whether its J314s tree enables the sleep
  node by default; then the same checks on the package, and the regular kernel is the deep-sleep kernel.
  `sleep-guard`, `off-after` and the nights' tooling already stand down for `[deep]`.
- A further upstream post (rows from this Mac on `main`) needs Corey's OK.
- Open and not needed for the fix: why a closed lid hits the gap (block below).

**2026-12-07, 16:45: the cause is found and a fix holds: the gpio power domain goes off under the enclave
in every deep-sleep entry; kept on, closed-lid sleeps work 5 of 5** (RESEARCH.md, "The cause: the gpio power
domain goes off under the enclave"; `results/hd-20261207/boot7-20261207/` to `boot10-20261207/`). `s2rhd` is
its fifth form (package a6fe190e): the enclave's node gets the gpio domain in the live tree, as the other
SoCs' trees list it. The block below is done or overtaken. Next, in this order:
- **Plain lid closes on the fifth form** (logind's suspend, the hooks, no alarm; wake by opening): done,
  3 of 3 (16:47 to 16:51). Next (tomorrow) a lid close with the charger plugged in under it (the dark wake and
  the re-entry: the failure of 12-03 that started this), and a night.
- **The upstream comment** is posted (15:54 UTC, Corey's "yes, post it"; aurora-silicon/linux#3534,
  issuecomment-7487703535). Watch the thread: which form upstream wants (the node's second domain, or the
  pin controller's syscore mark in `sleep-t6000.h` as T6020 and T8103 have it), and whether anyone's
  unmodified build goes deaf after `pm_test` platform. A further post needs a new OK.
- **Tomorrow (Corey, 12-07: "we'll have to do the next tests tomorrow"):** the charger under a closed lid
  (close on battery, 30 s, plug in, a minute, unplug, 30 s, open), then more lid closes for the count.
- **A proper build of the fix**: the line in the `.dtsi` instead of the initcall, which needs a bundle with
  the new trees (`install-direct.sh` takes a bundle per build), once upstream has said how it wants it.
- **Why the lid matters** is open: what the enclave does with the gpio domain, and how often with the lid
  shut. `pm_test` platform with `pm_test_delay` shortened, lid open and shut, on the fourth form's package
  (kept as `linux-s2rhd-7.3.0-s2rhd.v4.pkg.tar.zst`) or with `apple_sleep.sep_gpio=0`, would measure the
  time to deafness in each state. Not needed for the fix.
- When the runs are over: `sleep-test restore`; `pkexec /usr/local/bin/sleep-drain-radios off` puts the
  `radios-off` flag back before a night that is to be measured with it.

**2026-12-07, 15:45: the fourth form's run is in: nothing went to the enclave for 38 s before the request,
and it stayed deaf after the resume and after the lid opened** (RESEARCH.md, "The refused sleep's account";
`results/hd-20261207/boot6-20261207/`). Upstream, olivergreg's unmodified exact head slept under a closed
lid 8 of 8 on the same model (system firmware 26.5.2; ours is 26.6.2). Of the block below, the fourth
form's run is done; the rest stands in this order:
- **The awake probe on `s2rhd`**, a fresh boot (`sleep-test arm s2rhd`, Corey's restart):
  `pkexec bash ~/.local/share/sleep-drain/hd-20261207/lid-probe.sh boot7` (a password), the lid shut for
  two minutes, then open. Does `/dev/hwrng` stop answering at the close with no sleep at all? The probe
  reads for 15 s after the close, is quiet for 45 s (the failing sleep followed 38 s of silence) and reads
  again from 60 s on, which is why the lid stays shut for two minutes and not one. (Run that way at 15:49:
  its result is the next PR's.)
  - Deaf at the close: the lid itself. Then the same probe from a text console (no Hyprland lid binding, no
    lock), and on the regular kernel (is every lid close on this Mac doing this?).
  - Alive through it: the suspend under a closed lid. `lid-go.sh boot7 1.4` in the same boot for the
    failure with the probe's record before it; then the suspend's steps one at a time under a shut lid.
- **A second upstream comment**, with Corey's OK, once the probe has run: what the table named (nothing
  sent for 38 s; never read after the resume or the lid's opening), the answer to olivergreg's fprintd
  lead (Omarchy's unit lacks the line, and nothing reached the enclave at the close), the firmware
  difference. No more than one.
- **olivergreg's lead, cheaply:** a drop-in with `DeviceAllow=char-input r` for fprintd and one `lid-go.sh`.
  Only after the probe: if the enclave is deaf at the close with no fprintd contact, this isn't it.
- This boot (6) is spent: no further deep sleep is staged in it, and its enclave doesn't answer.

**2026-12-07, 15:00: a timed sleep under a closed lid dies too; the radios flag, logind and the hooks are
cleared** (RESEARCH.md, "A timed sleep under a closed lid dies too"; `results/hd-20261207/boot4-20261207/`,
`boot5-20261207/`). The block below is done: both of its trials ran and neither found the radios. Next, in
this order:
- **The upstream comment** is posted (14:08 UTC, Corey's "post it";
  aurora-silicon/linux#3534, issuecomment-7484595828): the rows, and a request for one lid close on an
  unmodified exact-head build. It promises what the host sent the enclave last: a second comment, with
  Corey's OK, when that is known. Watch the thread for a closed-lid row from anyone else.
- **The awake probe** (`boot5-20261207/lid-probe.sh`, `pkexec bash`, a password): does the enclave stop
  answering `/dev/hwrng` at the close itself, with no sleep? On the regular kernel first (no restart), then
  on `s2rhd`. Dead at the close puts it on the lid alone; alive puts it on the suspend under the lid.
- **What the host sent the enclave last: the fourth form** (RESEARCH.md, "The fourth form"; built and
  reviewed 15:30). A never-read request is a refused sleep now, and the log after it has the last 32
  messages either way and two minutes of the mailbox and the power word. To run it:
  `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd` (Corey's password), a restart,
  `status`, `names`, `syms`, `notes`, then `bash results/hd-20261207/lid-go.sh boot6 1.4` and Corey's lid
  close: shut for three minutes if the Mac is still alive under it (the script's second save comes 135 s
  after the refusal), then open. Read `lid-go-boot6-postmortem-{now,later}.txt`: which message came last
  before the request, and whether the enclave took the request once the devices were back. Then the awake
  probe in the same boot (`lid-probe.sh`), before the restart that boot needs anyway.
- **The lid without the lock:** `lid-go.sh` from a text console (the compositor off its VT gets no lid
  event, so no lock and no fingerprint daemon). A failure there leaves the kernel and the hardware.
- **An unmodified head**, if upstream doesn't run one: 784a855d with no local patch, one lid close. Without
  notes it says only "dead", which is what the row needs.
- `s2rhd` isn't selected (`sleep-test arm s2rhd` before the restart for any of the above but the first
  probe). The `radios-off` flag is still removed: `pkexec /usr/local/bin/sleep-drain-radios off` puts it
  back before a night that is to be measured with it. `sleep-test restore` when the tests are over.

**2026-12-07, 13:45: the enclave is stuck, not slow, when it fails; `go` never fails untraced and the lid
does; the lid's sleeps run our `radios-off`** (RESEARCH.md, "The enclave answers in 14 ms or not at all";
`results/hd-20261207/boot3-20261207/`). The next boot of `s2rhd` (to be armed; Corey has the Mac until
about 14:10), everything untraced, each step said to Corey before it runs:
- `status`, `names`, `syms`, `notes`.
- **The radios, without the lid:** `rfkill block wlan; rfkill block bluetooth` as the user (`/dev/rfkill`
  has the ACL) around a `go 30`, unblocked after the wake. The gap matters and `go` isn't instant: in boot
  3's sixteen its "writing mem" line came 27 to 58 ms after pkexec started and "PM: suspend entry" 19 to
  68 ms after that (`results/hd-20261207/boot3-20261207/timing-boot3.txt`), while the hook's block at 13:27:42.278 is the journal's last line but one, a few ms before the
  suspend. So the block goes in the background, timed to land inside the helper's run (`go` started, the
  block 40 to 120 ms later, the offset stepped), and **each run's gap is read from the journal** (the
  rfkill line against "PM: suspend entry") before a clean run counts for anything. If no offset gets under
  about 10 ms, the helper gets a step for it (a change to `direct/sleep-test`, with its review). A failure
  here puts it on the radios' teardown racing the suspend, which a plain user can do to this kernel and
  so is upstream's to hear after all.
- **The lid, with the radios left alone:** `pkexec /usr/local/bin/sleep-drain-radios on` (it removes the
  flag; a password), then Corey's lid closes, five, 20 s each. All five waking, against two of three with
  the flag, points the same way from
  the other side; a failure says the flag isn't needed and the row for upstream stands as a plain lid close.
- Whichever it is, the rest of the lid's path is next in the same manner (the snapshot's reads, a
  `systemctl suspend` with the lid open).
- Put the flag back (`sleep-drain-radios off`) when the day's runs are over, if a night is still to be
  measured with it.
- The PR's row waits for this: "it fails at a lid close" is only true of a lid close with our hook so far.

**2026-12-07, 13:00: the lid-and-charger sleep worked once untraced; the enclave's timeout is intermittent
and not the trace's** (RESEARCH.md, "Untraced, one lid-and-charger sleep works";
`results/hd-20261207/boot2-20261207/`). The block below is superseded where it blames the trace. `s2rhd` is
rebuilt at the same head with the enclave's times logged, a 35 s wait and a stamp on the record. Next:
- Install it (`pkexec bash .../direct/install-direct.sh s2rhd`, Corey's password), restart, `status`,
  `names`, `syms`, `notes`.
- **Sleeps in numbers, all untraced:** `go 30` in a row, ten or more, reading each wake's "local debug:
  sleep request read after" line. The range of the answer's time is the first result: a tail toward
  seconds says slow, a flat few milliseconds says the failures are another state.
- A failure now does one of two things. It wakes with the LATE warning: the enclave was slow, by that much,
  and the fix to propose upstream is about the limit and what the enclave is busy with. Or it panics after
  35 s: `decode` the row; the stamp says whether the outbox was empty before the request and whether it
  ever read empty.
- Then lid closes by Corey, as many as they have patience for, since both lid failures were lid sleeps'
  entries (one a re-entry) and `go` has failed only traced. One long idle before a close (30 min or more),
  as before 12:11's, is a variable worth one try.
- The PR is owed, with Corey's OK: this Mac's rows at the head (11 of 13 today; the lid-and-charger sleep
  that worked; the two that ended at the enclave's request, with the record), RyanTheTide's two questions
  answered. Not before the times are in: "slow or stuck" is what the author will ask.

**2026-12-07, 11:30: untraced the head sleeps (3 of 3); traced at level 2 its fourth sleep ended at the
enclave's request, unread** (RESEARCH.md, "The PR's head of 12-07 sleeps and wakes untraced";
`results/hd-20261207/boot1-20261207/`). The trace is now the suspect for the enclave's timeouts, this
morning's lid run included. The next boot of `s2rhd` (armed), **everything at level 0** until the last step:
- `sleep-test status`, `dark-crumbs names` and `syms` (a detail record needs them), `notes` saved.
- `go 30` twice, untraced: the boot is as the last one was.
- Corey's lid-and-charger run, untraced: on battery, lid closed, 30 s, the charger in, a minute, lid open.
  A wake at the lid is the result upstream's head is owed. The dark login screen: `notes` and `decode` after
  the restart say where (0xb1 untraced would put the enclave's timeout on the dark wake after all).
- If it woke: `go 30` four more times (a fourth and later untraced sleep in one boot on this head).
- Last, since it may end the boot: `trace 1`, `go 30`, and no second traced sleep after it. Level 1 has the
  crumbs' SPMI writes without the one-at-a-time order. One traced sleep per boot, at the same place after
  the same untraced sleeps: a level 2 right after a level 1 that woke would be one sleep later, and which
  sleep of the boot it is may itself matter. Level 2 at that place is another boot's, if the answer is
  still wanted then.
- Then the row for the PR (an OK from Corey first): the untraced sleeps at 784a855d on aura 1.0.0b20, the
  lid run's result, RyanTheTide's two questions answered.

**2026-12-07, 10:30: the PR's head of 12-07 is built with the trace, with a bundle of its own** (RESEARCH.md,
"The PR's head of 12-07 with the trace"; `results/hd-20261207/`). The block below still holds from its second
point on; its first is done. In that boot, in this order:
- `sleep-test status`: the loader reads 1.0.0b20, the mailbox and the sleep driver's line are there, the
  enclave is bound. `systemctl is-failed speakersafetyd` and the fingerprint line, which were wrong on the old
  bundle's trees.
- `dark-crumbs names` and `syms` to `~/.local/share/sleep-drain/hd-20261207/`, `notes` saved.
- Untraced first (level 0, as a user has it): `go 30` three times. Those are the exact-head rows.
- Then `trace 2`, `go 30` (the dry run), and Corey's lid-and-charger run. A wake at the lid: the head's own
  WiFi handling and whatever else changed carry it, and the enclave's timeout was this morning's alone or is
  timing. The dark login screen again: `decode` the row; 0xb1 with the new flags says which of the enclave's
  candidates it is (RESEARCH.md); anything else is a new place.
- If the regular kernel misbehaves on this bundle (it boots through it too): `sleep-test restore`, restart.

**2026-12-07, 10:00: the WiFi panic is gone in one run; the enclave doesn't answer the re-entry's sleep
request; upstream's head moved** (RESEARCH.md, "With the WiFi wait"). The record of 09:46 reads 0xb1: the
sleep after the charger's dark wake got to the entry's commit (notes 0x29, attempt 3) and the enclave's SLEEP
request timed out, which is a panic by design. Upstream's head is 784a855d now, with a WiFi wait of its own
and most of what we reported. Next, in order:
- **Build the new head with the trace carried over** (the trace only: the WiFi and SMC changes are
  upstream's now), as `s2rhd` again, results in `results/hd-20261207/`. Check first what it needs from the
  loader and the device tree: its author ran it on aura 1.0.0b20 with its own tree, this Mac's bundle is
  1.0.0b17 with the trees of 12-03.
- **Rows at that head:** `go 30` a few times (untraced: level 0), then the lid-and-charger run at level 2.
  An exact-head row is what the PR's readiness check lacks; posting it is Corey's to OK, as is an answer
  to RyanTheTide's two questions (this J314s at dea5e8b9 with notes on: passes, `a5 7e 03 0N 80` after a
  wake; the wake-reason map: not at that head, and the sleeps passed without it).
- **The enclave's timeout, if the new head has it too:** read what the enclave asks of its host after a
  wake (`sep.rs`: the endpoints' traffic after `sleep_kick()`, the settle work, what runs on a freezable
  workqueue or needs user space), then record it: the time from the kick to the request, and what the
  enclave last sent, in the 0x31 record's spare values or a second record.
- **After the tests:** `sleep-test restore`.

**2026-12-04, 14:45: it is an SError inside a faulting access; a fix to try in the WiFi driver's suspend is
built** (RESEARCH.md, "The panic is an SError"). The record of 14:12 reads 0xb5 with `el1_abort`: a kernel
access to a device faulted in the suspend after the dark wake, at the WiFi function's turn. The kernel patch
now has (a) the fix candidate: the WiFi function's prepare callback waits up to 5 s for the probe its resume
started after a deep sleep, and refuses the sleep if that isn't done (in the prepare phase, since the probe
registers devices: the adversarial review); (b) record 0x34, which names the function whose
access faulted. Next:
- **Install the build** (Corey's password): `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd`,
  then a restart.
- **In that boot:** `dark-crumbs names > names-boot4.txt`, `dark-crumbs syms > syms-boot4.txt`, `notes`,
  `sleep-test trace 2`, `go 30`, the rows saved. Then Corey's run as before, the charger's time noted, the
  lid opened three minutes after it.
- **Reading it.** Awake at the lid with a wake in the journal, "suspend during a probe: the probe is done
  after N ms" and "the trace over after N re-entries": the fix works at level 2; then level 1, level 0
  (`trace 0`: no crumbs, as a user has it), the lid-and-charger sequence a few times, a night. "... the sleep
  is refused" and the Mac awake under the lid: the probe can't finish while user space is frozen; the fix
  then has to keep the resume from probing in a dark wake, or do it in place as Bluetooth's does. 0xb4: the
  function whose access faulted, and it isn't cured by the wait. 0xb8..0xbd: something is stuck in a
  suspend or resume callback (the watchdog's record names it). A panic's mark on a crumb of the prepare
  phase, or a sleep with no end: not read as the wait (it ends by itself after 5 s with a refusal in the log,
  and a crumb says the phase and the device, no more); look at the device and the record.
- **If it works, upstream** (Corey's OK for the post, no AI attribution): the three records and the change,
  as a report on #3534 for the J314s with a patch its author can take or redo. One post, not three.
- **After the tests:** `sleep-test restore`.

**2026-12-04, 14:00: at level 2 the panic comes with the WiFi function's suspend running, and it is neither
the watchdog nor an oops; the next build records every panic in a trace** (RESEARCH.md, "Level 2 on the
third build"). The lead: an SError from an access to the WiFi function while its probe after the deep sleep
is still running on a worker and the dark wake's suspend comes for it. Next:
- **Install the build** (Corey's password): `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd`,
  then a restart.
- **In that boot:** `dark-crumbs names > names-boot3.txt`, `dark-crumbs syms > syms-boot3.txt`, `notes`,
  `sleep-test trace 2`, `go 30`, the rows saved. Then Corey's run as before, with the charger's time noted.
- **Reading it:** 0xb5: an SError, with the function it interrupted (a brcmfmac function: the probe's worker
  or the suspend callback; then the fix to try is the WiFi driver's suspend waiting for, or calling off, a
  probe that is under way, as its J713 path already does with `setup_complete`). 0xb6: a `panic()` call,
  with its caller. 0xa2 once more: the PMU doesn't take six bytes from the panic's notifier, and the record
  has to go another way (the message's bits in the one byte it does take).
- **Then:** the fix in the driver the record names, tried here (a change to the kernel patch: rebuild,
  hash, one review), and upstream what the records show, with Corey's OK for the post.
- **After the tests:** `sleep-test restore`.

**2026-12-04, afternoon: on the head the charger's wake is recorded as dark and the next suspend ends in a
panic; `s2rhd`'s third build says what panics** (RESEARCH.md, "The PR's head under the lid"). The first run
on `s2rhd` (level 1): 0x6008 reads 0xea (dark, USB-C_plug alone), the record is a suspend-phase crumb with the
panic's bit, and the Mac restarted by itself. What panicked (the 60 s watchdog, an oops, another panic) the
record can't say. The third build adds the watchdog's own record (the stuck device, the function its task
waits in) and an oops's (the function it is in). Next:
- **Install the third build.** Corey's prompt: `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd`
  (the package by its recorded hash, the kernel selected for the next boot), then a restart.
- **In that boot:** `direct/dark-crumbs names > names-boot2.txt` and `direct/dark-crumbs syms > syms-boot2.txt`
  (in `~/.local/share/sleep-drain/hd-20261204/`), `sleep-test notes`, **`sleep-test trace 2`**, `go 30` (level
  2's dry run), the rows saved.
- **Then Corey's run**, as before, with one thing more: the time the charger goes in, to the second if it is
  easy (a phone's clock). On battery, lid closed, charger in about 60 s later, three minutes, lid opened.
  If the screen is dark: caps lock, a short press of the power key, then the long one.
- **Reading it** (`decode --names ... --syms ...`): 0xb8..0xbd, the watchdog: the device and the function
  its callback waits in, and that is where to read the head's source. 0xb7, an oops: the function. 0xa2
  again: another panic, with the callback that was running (level 2), unless the PMU didn't take the
  watchdog's or the oops's record. 0x2f with the Mac awake: it worked at
  level 2, and the failure needs the devices side by side (repeat at level 1 on this build).
- **Then:** a fix in the driver the record names, tried here first (a change to the kernel patch: rebuild,
  hash, one review), and upstream what the record shows about the head's re-entry on a J314s, with Corey's OK
  for the post and no AI attribution.
- **Open:** why the Mac restarts after that panic with `PANIC_TIMEOUT` 0; `speakersafetyd` failing and the
  fingerprint matching unavailable in s2rhd's boot (the bundle's trees aren't this head's: a bundle with its
  own is the first thing to try for those); which of level 3's crumbs ends the enclave's sleep.
- **After the tests:** `sleep-test restore`.

**2026-12-04: the hang is the Bluetooth driver's, upstream's head has it fixed; the kernel `s2rhd` is built**
(RESEARCH.md, "A charger under the lid: the re-entry hangs in the Bluetooth driver's suspend"). Two runs on
`s2rdw` with crumbs, at trace levels 1 and 2: after the dark wake the kernel goes back to sleep (the SMC
count's part) and hangs in `hci_bcm4377`'s suspend, which waits for a firmware boot queued on a work queue
that a dark wake leaves frozen. The PR's head of 12-03, dea5e8b9, has that fixed through `main`. Next:
- **`7.3.0-s2rhd`** (`results/hd-20261204/`): that head with our patch. Corey's prompt:
  `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rhd --remove s2rcf` (the helper with the
  new name, s2rcf off `/boot` for room, the kernel installed and selected; the bundle stays), then a restart.
- **In that boot:** `direct/dark-crumbs names > FILE`, `sleep-test status` and `notes`; `sleep-test trace 1`;
  `go 30` (the dry run; 0x6008 then reads 0xbf: a full wake, no bit in the SMC's record); the rows saved.
  A kernel that doesn't boot, or a `go` that doesn't wake, is a result too: the head on this Mac, which
  upstream asks for. Its trees aren't the bundle's: a boot problem that looks like the device tree's is the
  cue for a bundle with its own.
- **Then Corey's run**, as before: on battery, lid closed, charger in about 60 s later, two minutes, lid
  opened. (a) It wakes at the lid: the journal has "wake record ... USB-C_plug", "dark wake N without a
  sleep policy", the second sleep and "the trace over after N re-entries". (a') Awake under the closed lid
  when it is opened (the screen on at once, no wake at the lid in the journal): the head took the dark wake
  back for a second wakeup that was pending, and the journal says which. (b) Dark: wait until three
  minutes after the charger went in (the watchdog's panic comes 60 s into a hang), look at caps lock, try
  a short press of the power key, then the long one; the rows name the device with its whole crc16, and
  0x6008 the wake's reason.
- **If (a):** repeat it, and the lid closing during a sleep; an untraced run (`trace 0`); a night. Then
  upstream, with Corey's OK for each post and no AI attribution: the exact-head J314s rows they ask for, the
  SMC count as a patch (with a cap on dark wakes in a row without a policy and the reply-vector note), the
  T6000 wake reasons as device tree properties, which is how that head wants them.
- **Open:** which of level 3's crumbs ends the enclave's sleep (late, noirq or early: only if needed);
  whether anything but the boot chain clears 0x600d and 0x600e; a bundle with the head's own device trees.
- **After the tests:** `sleep-test restore`.

**2026-12-03, evening: fixing the lid-and-charger failure ourselves; the kernel `s2rdw` is built**
(RESEARCH.md, "Why the test branch stays awake under the lid"). Corey: "why not try to solve these things
ourselves". The refusal's cause is read out of the source (the SMC driver counts a dark wake only on a board
with a sleep policy, so on the J314s the re-entry's guard never waits); what kills the machine when the
re-entry goes ahead is the open half, and `7.3.0-s2rdw` is built to find it: the fix, plus crumbs in the
PMU's scratch through a dark wake and the sleep after it. Next, in order:
- **Set-up (12-03 16:04-16:07, two prompts, stopped twice, each time with nothing selected and the stock
  loader live):** `install.sh` from main ran; the out-of-date stock backup is out of `/boot` (a copy in
  `/var/lib/sleep-drain/ref-loader/old-stock-c7af57a0.bin`); `/boot` had 57 MiB free and s2rdw needs about 106,
  so **`s2rpr` was removed** (its package is kept; `s2rcf` stays); s2rdw is installed. Then `ref-loader`
  refused the 11-30 bundle: it ends with the U-Boot of before the update. **The bundle is built again**
  (`boot.bin.aura-20261203`: the same aura binary and device trees, byte for byte up to U-Boot; then
  `uboot-aurora 2026.07.aurora12`), and `direct/install-direct.sh` names it (#160). **Done 16:10:**
  `install-direct.sh s2rdw` ran to its end: the stock loader kept as `boot.bin.stock` (sha256 fea612dd...,
  the aura package's), the bundle live (437954ea...), `s2rdw` selected for the next boot. The 11-30 aura with the new
  U-Boot has since started this Mac twice (16:14 `s2rdw`, 16:18 the regular kernel).
- **The first boot of `s2rdw` (16:14) and its dry run (16:16): a panic at the enclave's sleep request**
  (RESEARCH.md, "The trace's dry run ended in a panic"). The rebuilt bundle started the Mac. `sleep-test go 30`,
  traced in full, never woke: the notes stop at 0x29 (the call after it is the enclave's stop), the crumb's
  first byte has the panic's bit, and its record is cut short at the fourth byte in the noirq phase. Corey
  restarted with the power key. Which part of the trace did it isn't shown.
- **The second build** (same name; `results/dw-20261203/`): nothing traced until `sleep-test trace LEVEL` asks
  (1: crumbs outside late, noirq and early; 2: and one device at a time; 3: all of it, the first build), the
  dry run on request, and a detail record before the enclave's two panics and for any other panic in a sleep.
  **Set-up, one prompt:** `pkexec bash /home/corey/src/sleep-drain/direct/install-direct.sh s2rdw` (the helper
  with `trace`, the kernel reinstalled from the new package, selected for the next boot), then the restart.
  **Done 16:47** (#162 merged, the installed `vmlinuz` compared with the build's). **The Mac as left:** the
  regular kernel running, the bundle as second stage, the next boot `aurora-test-s2rdw`, then GRUB's default
  again; the PMU rows as the first build's dry run left them (`e4 46 04 9c 00 00` at 0x6009, `a5 29 00 01 80`
  at 0x8308). With the bundle live a restart that fails before GRUB can't run `ref-loader recovery-notes`:
  the saved copy of those notes is to be at hand outside the Mac before it.
- **In that boot, in this order** (each step that ends dark is a restart with the power key, then
  `sleep-test notes` and `direct/dark-crumbs decode --names FILE` on its 0x6000 row; a detail record that the
  row saved before already had may be that one kept: the 0x8308 row says how far this sleep got, not when the
  record was written):
  1. `sleep-test status` (its `trace:` line reads level 0, no dry run), `direct/dark-crumbs names` saved outside
     `/tmp`, `sleep-test notes` saved.
  2. `sleep-test go 30`, untraced. It has to wake as `s2rcf` does: the first sleep of this source with the SMC
     change and the idle hooks. If it doesn't, the row has 0x31, 0x32 or 0x3e, and the trace wasn't the cause.
  3. **The run, Corey's hands, untraced:** on battery, close the lid; about 60 s later plug the charger in;
     wait two minutes; open the lid. (a) asleep again and awake at the lid, the journal has "dark wake N without
     a sleep policy", the wait and the second sleep, and "dark wake: the trace over after N re-entries": the
     fix works. (b) dead or reset: the notes say how far the re-entry got (attempt, step), and a panic leaves
     its detail record; on a dark screen, caps lock and the keyboard light first, then the power key.
     (c) refused again: the journal says how long the guard waited.
  4. Only after (b): the next boot of `s2rdw` (`sleep-test arm s2rdw`), `sleep-test trace 1`, `go 30` as that
     level's dry run (the row then decodes to a 0x2f record with bit 6, the journal has "dark wake: the dry
     run over ... level 1"), and the run again with the crumbs. Level 2 the same way if 1 names nothing.
- **Done 12-03, 16:53-17:00 (RESEARCH.md, "The second build, untraced"):** step 2 woke (32 s, untraced).
  Step 3 ended dark, its wake's source not recorded: a first lid sleep was ended by the lid at 58 s, a second
  began at 17:00:03 and the Mac was restarted with the power key; the notes read attempt 3, step 0x7e (back
  from the sleep, no next `.prepare`), and no panic record. Whether the charger went in while the Mac was
  still asleep under the closed lid, the lid and the keys untouched until after, is asked of Corey: only
  then does it count as a run of the SMC change. The next run's own evidence is the crumb: a
  whole record with a crumb's phase and without the dry run's bit (not a detail record) means a wake was
  dark (a port's, the lid closed); the dry run's record still there means inconclusive. That the port was
  the charger's is then still inference in a run that ends dark (RESEARCH.md): **the next build keeps the
  SMC's wake record across the restart**, and until then such a run is written up as "by inference". **Next is step 4**, with Corey, in the morning: **the Mac as left** has the
  regular kernel running, the bundle live and `aurora-test-s2rdw` selected for the next start. In that
  boot: `sleep-test trace 1`, `go 30` (the dry run of level 1), the rows saved, then the lid, the charger
  60 s later, two minutes, the lid. Ask what was done at 16:59 (the lid opened at 58 s: on purpose?).
- **Open, and not in the way of the run:** which part of the full trace ends the enclave's sleep (a dry run
  at 2, then at 3, each a possible restart: only when the run needs those levels, or for the record); why
  the PMU didn't answer for a crumb's fifth byte at the end of the noirq phase.
- **Then:** (a) repeated a few times, and the lid closing during a sleep (the other dark wake this board
  has); the fix goes to olivergreg as a patch on his branch (Corey's OK for the post, no AI attribution; a
  cap on dark wakes in a row without a policy belongs in it, and the note about the reply's vector).
  (b) the named driver's suspend or resume read for what a dark wake leaves it in.
- **After the tests:** `sleep-test restore` (the stock loader back; the stock it keeps is now the aura
  package's).

**2026-12-03, afternoon: the system update is in; the power-off hook runs on the kernel's own alarm**
(RESEARCH.md, "After the update"). **The Mac as left:** `7.3.0-4-1-ARCH` (linux-aurora 7.3.0.aurora4, the
`rc` repository; s2idle), the stock second stage, which is now the `aura` package's, nothing selected,
`radios-off` and `off-after` at 25, #155 and #157 installed. Next:
- **`sleep-drain-log` deleted its own snapshots; fixed (#157, installed 12-03 afternoon):** `prune` counts
  snapshots only, and `sleep-drain-diff` without an argument takes the latest one. Not yet seen on a real
  sleep: the next one should leave `/var/log/sleep-drain/<date>T<time>/{pre,post}`.
- **A night on the new kernel is a new baseline** (the `WKTP` write, 2,400 commits): one valid night with
  `off-after` switched off, when Corey can spare the charge, before anything is compared.
- **olivergreg's answer** on aurora-silicon/linux#3534 (two posts of ours unanswered, 12-02 and 12-03).
- **Deep-sleep tests need the bundle back, and the stock is now aura itself.** In order:
  `ref-loader verify-recipe`; remove the old backup and its record by hand as root
  (`/boot/m1n1/boot.bin.stock`, `/var/lib/sleep-drain/ref-loader/stock.sha256`); then
  `pkexec bash .../direct/install-direct.sh NAME`. Open before that: whether the bundle is still needed at
  all (the stock aura may give `/chosen/aurora,s2r-mailbox` already; what a test kernel lacks under it is
  its own device trees with the sleep node), and whether the test kernels boot through the packaged aura.
- **Don't test the hook's alarm with Corey's session open:** an alarm of the hook's that ends a sleep powers
  the Mac off with the lid open too (the idle case). A timed test arms its own alarm
  (`pkexec rtcwake -d rtc1 -m no -s N`), which the hook leaves alone.
- Small: `rtc-alarm-test/check`, `e1-hook/check`, `sleep-peek` on the kernel's alarm (`rtc1`); B2's patch
  series against what the kernel now has; `sleep-drain-alarm.service` could go once no kernel here lacks
  the alarm.

**2026-12-03, midday: the PR's kernel dies when a charger is plugged in under a closed lid, 2 in 2**
(RESEARCH.md, "A charger plugged in under a closed lid"). `7.3.0-s2rpr`: one reset, one dead until the power
key, both with the notes at `a5 7e`; the same plug with the lid open wakes it. 23 wakes in 26 there. On
`7.3.0-s2rcf` at 15% battery the copy of 12-01 didn't hang: the eighth refused re-entry in eight, the Mac
awake under the lid for 13 minutes; 26 wakes in 27. 12-01's hang now reads as this failure, once on the
test branch; not shown. **The Mac as left (12-03 afternoon):** the regular kernel (`7.3.0-1-1-ARCH`, s2idle)
after run 5's power-off, **the stock second stage back** (`sleep-test restore`, ahead of the system update,
see below), nothing selected for the next boot, on the charger. Next:
- **The follow-up on aurora-silicon/linux#3534 is posted** (12-03, Corey's OK: issuecomment-7378478118; the
  text is `~/.local/share/sleep-drain/drafts-20261203/3534-charger-on-pr.md`). Two posts in two days there
  and no answer yet to either: a further one needs a new OK and a reason.
- **Until a build fixes it, a charger and a closed lid don't go together on either test kernel:** the PR's
  can die, the test branch's stays awake under the lid.
- **(Done 12-03 13:36, see the block above; it brought aurora4, not aurora6.) The system update (Omarchy 4.6.0rc3, linux-aurora 7.3.0.aurora6) is Corey's to run, read first**
  (RESEARCH.md, "The update to 7.3.0.aurora6, read before it runs"): no T6000 deep sleep in it. After it and
  the restart: `install.sh` (the alarm modules for the new kernel; Corey's password) and a one-minute lid
  close to see s2idle still works. This SMC has `WKTP` as one writable byte (the dump of 11-18, flags
  0xd0), so the new kernel writes it at boot and after every full wake: a variable for nights; the kernel
  log says if the write fails. To test deep sleep again the aura bundle goes back, in this order: the
  update's hook rewrites `/boot/m1n1/boot.bin`, so `ref-loader verify-recipe` first (the live file must be
  what the packages build now); then the old backup and its record go, by hand as root
  (`/boot/m1n1/boot.bin.stock` and `stock.sha256` in `ref-loader`'s state directory: `install` refuses an
  older stock than the recipe's and says so); then `pkexec bash .../direct/install-direct.sh NAME`, which
  keeps the new stock. The test kernels sit beside the regular one and stay; nights on the new regular
  kernel don't compare with the old ones.
- Open on the PR's kernel: the charger pulled under a closed lid; a plug with a longer wait before the lid
  opens.

**2026-12-03, morning: a first night on the test branch worked** (RESEARCH.md, "A first night on the test
branch"). 17.5 hours on a lid close, woke on the lid, 94% to 93%; 25 wakes in 26 on `7.3.0-s2rcf`.
`sleep-guard`'s fix is merged (#150) and installed (12-03 11:13, `install.sh` on `7.3.0-s2rcf`: only
`sleep-guard` differed; the module builds were skipped there, the regular kernel's copies kept). Corey needs the Mac: **sleep tests are paused until they
say.** **The Mac as left:** running `7.3.0-s2rcf` (that same boot), on battery, the aura bundle live,
`aurora-test-s2rcf` selected for the next boot. Next:
- **olivergreg's answer** on aurora-silicon/linux#3534 (none by 12-03 morning). A further post needs Corey's OK.
- **The guard's power-off itself hasn't run since the fix:** the first lid close below the threshold on the
  regular kernel (s2idle) is its test, and it passes only if the Mac is found powered off. "powering off" in
  `journalctl -u sleep-guard` is the attempt; a line "logind refused the power-off or it failed (...)" after it
  says why it became a suspend.
- The rest as below.

**2026-12-02, evening: 12-01's lid close was `sleep-guard`'s; a copy of it didn't hang; the guard has a bug**
(RESEARCH.md, the same section, parts 2c and 4). `7.3.0-s2rcf`: 24 wakes in 25. Seven dark wakes for the charger under a
closed lid (six in the lid-and-charger runs, plugged and pulled, a minute in and at the close; the seventh in
the copy below): the re-entry refused every time, no hang. The
hang of 12-01 began 33 s after the lid closed (the guard's grace at 14%, its power-off refused), the panel
already off; `guard-path.sh` copies that, and one run with the charger didn't hang. First in order now:
- **`sleep-guard`'s power-off is fixed (#150; installed 12-03, see above):** it asks logind itself for the
  power-off (`PowerOffWithFlags`, inhibitors enforced by logind; systemctl's session check isn't in the
  way), and it stands down where the next suspend is deep sleep (`mem_sleep` with `[deep]` selected and no
  `MemorySleepMode=` in sleep.conf selecting another mode first). From 2026-11-19 at the latest until that
  install a low battery suspended instead.
- **The hang itself: not reproduced, and out of cheap tries.** What 12-01 had that no run since did: the
  battery at 14%. If it comes again, the notes and the caps lock LED first. Otherwise olivergreg's answer.

**2026-12-02, late afternoon: a lid close wakes; a charger under a closed lid wakes it and the re-entry is refused**
(RESEARCH.md, "The test branch: a lid close wakes"). `7.3.0-s2rcf`: 17 wakes in 18 at that point (19 in 20 after the repeats below). A 72-minute lid close woke
on the lid. Lid closed, charger in a minute later: a clean deep wake ("USB-C_plug"), a dark wake whose
re-entry the SMC's prepare refused (-16), systemd's fall-back to s2idle over at once, the Mac awake under the
closed lid. No hang. s2idle by itself wakes (61 s, the alarm). Corey doesn't remember 12-01's charger.
**The Mac as left:** running `7.3.0-s2rcf`, on the charger, `aurora-test-s2rcf` selected for the next boot.
This block's order replaces the one below where they differ:
- **The one reply on aurora-silicon/linux#3534 is posted** (Corey: "post it"; comment 7349103977, the text
  in `~/.local/share/sleep-drain/drafts-20261130/3534-reply-cf.md`): both nights, the series, the hang with
  its notes, the refused re-entry with its log lines. Watch for olivergreg's answer; a further post needs
  Corey's OK again.
- **The lid-and-charger run was repeated twice: the same refusal, three of three, no hang** (19 wakes in 20
  on the branch). Still open, a minute of Corey's time: the charger plugged in just as the lid closes
  (olivergreg's known case); and the same run on the PR's kernel, which has the dark wake too.
- The rest as below (the helper's timed sleep through systemd, the meter).

**2026-12-02, early afternoon: the test branch hung once, on its only lid close; eleven timed sleeps all came back**
(RESEARCH.md, "The test branch hangs on its first lid close"). `7.3.0-s2rcf`: 15 wakes in 16 sleeps; the one
failure is the lid close of 12-01 13:00 (notes `a5 7e 03 05 80`: the wake came back as far as the kernel, then
nothing; power key). Eleven sleeps with the alarm armed on 12-02, 20 s to 59 minutes, all came back: nine by the alarm, two by a key. `7.3.0-s2rpr`: a second night,
21.5 hours on a lid close, woke on the lid, about 55 mW by the gauge (the first night: 100 to 125; not
explained); 21 wakes in 22. **The Mac as left:** running `7.3.0-s2rcf`, awake, on battery, the aura bundle
live, `aurora-test-s2rcf` selected for the next boot (so that a forced restart lands on an experimental
kernel, never the regular one under the bundle). Next, in order:
- **Ask Corey when the charger went in on 12-01** (the battery rose 21 Wh between 13:00 and 13:24: probably
  soon after the lid closed). If so, the lead is a charger event during the entry or the sleep.
- **The lid close on the test branch, with Corey:** lid shut 20 minutes or more on battery, nothing plugged
  or unplugged, then opened. Then, if that wakes, **the charger test:** a timed sleep (`go 300`) with the
  charger plugged in a minute into it; and the same on the PR's kernel. A hang is the power key; the next
  boot is selected.
- **Then the one reply on aurora-silicon/linux#3534** (below): it now carries the hang with its notes, the
  series and both nights. Draft to bring up to date, Corey's OK before it goes.
- **A helper action for a timed sleep through systemd** (arm the alarm, nothing more) would let the lid's
  path be tried without Corey; a change to `direct/sleep-test`, so a PR with the adversarial review.
- **The gauge can't measure a sleep of hours** (readings 0.2 to 0.4 Wh apart within 15 s): the figure for
  upstream needs the USB-C meter or several nights.

**2026-12-01, morning: the first night in deep sleep worked** (RESEARCH.md, "The first night in deep sleep").
Lid closed at 16:45, opened at 09:52: 17 hours, woke on the lid, about 100 to 125 mW (s2idle: about 1.9 W),
4% of the battery. 20 wakes in 21 sleeps of the PR's kernel now. **The Mac as left:** still that boot of
`7.3.0-s2rpr`, the aura bundle live, `aurora-test-s2rpr` selected for the next boot; `s2rcf` (olivergreg's test
branch, notes on) installed beside it, not yet booted. Next, in order:
- **The reply on aurora-silicon/linux#3534: one reply, after the test branch's series below.** Corey,
  12-01: "lets wait until we have data from this morning to post to oliver". It carries the night, the count
  and the branch's result (draft: `~/.local/share/sleep-drain/drafts-20261130/3534-reply-cf.md`, to be
  brought up to date and shown to Corey for the OK before it goes).
- **Their test branch, begun 12-01** (RESEARCH.md, "The author's test branch, first boot"): booted, four
  sleeps, four wakes, three by the keyboard within seconds, one by the alarm; Corey needed the Mac and the
  series is paused. **The Mac as left then:** running `7.3.0-s2rcf`, `aurora-test-s2rpr` selected for the next
  boot. When Corey says: a series by the alarm with nobody at the keyboard (60 s, short ones, 300 s), a long
  one; then the one reply above.
- **Making it the daily setup, if Corey wants to keep sleeping this way:** it holds only while the test kernel
  and the bundle are selected by hand; the lasting way is the PR merged and Omarchy's packages carrying it
  with aura. Until then: `sleep-test arm s2rpr` before each restart, or a GRUB default (ask Corey first).
- **The helper's limit** to 3540 s, and **the report's column** for deep sleeps (`avg_mw`, not `avg_mw_cc`).
- **The nights' power-off hook** has nothing to arm on this kernel, and with 100 mW asleep it may not be
  needed; decide with Corey. The `radios-off` flag was on for the night: one night without it.
- **The measurement** with the USB-C meter, if a second figure is wanted.

**2026-11-30, late afternoon, continued above: sixteen wakes in seventeen; Claude runs the sleeps itself** (RESEARCH.md,
"Twelve deep sleeps in a row"). The PR's kernel booted as an ordinary system woke twelve times out of twelve
in one boot (15 s to 300 s alarms), run through `direct/sleep-test` without a password or a restart between
them. On aurora-silicon/linux#3534 our three comments are now one (7275637589; 7278478717 and 7280987977 are
deleted). olivergreg answered (7281948796): their only known failure is an event in the last stage of the
entry; about 90 to 110 mW asleep on theirs; and a test branch, `test/t6000-s2r-commit-fixes` (c02b26ef), which
they ask us to try for its new note 0x7c. **The Mac as left:** in the experimental kernel `7.3.0-s2rpr`, the
aura bundle live (`boot.bin.stock` kept), `aurora-test-s2rpr` selected for the next boot;
`pkexec /usr/local/lib/sleep-drain/sleep-test restore` puts the stock loader back and clears the selection.
**The helper and its installer (`direct/sleep-test`, `direct/install-direct.sh`) are in PR #141, not yet on
`main`:** until it merges they are on its branch, `tool/test-kernel-modules`, and the helper is installed on
this Mac from there.
Next, in order:
- **Their test branch here:** built as `7.3.0-s2rcf` in `~/.local/share/sleep-drain/cf-20261130/` (its
  `build.sh`; the source and build tree are `pr3534-20261130/linux` and `kbuild`, now on c02b26ef), installed
  beside `s2rpr` by `direct/install-direct.sh s2rcf` (one password; the script's NAME argument comes with
  #141), then a series with the direct helper and
  the notes read after each (`sleep-test notes`). A restart needs Corey for the disk's password.
- **A reply on the PR** with that result and the note that our rows crossed, with Corey's OK
  (`~/.local/share/sleep-drain/drafts-20261130/`).
- **Longer and real sleeps of the PR's kernel:** an hour by the alarm; a lid close and open by Corey; a night
  on battery. A reset in any of them: `sleep-test notes` first, then that boot's log.
- **The measurement** with the USB-C meter (theirs: 90 to 110 mW).
- **The nights** on the new kernel (the alarm modules don't load there; `rtc-apple-pmu` is built in), and
  Touch ID's enrolment, lost with the kernel update.

**2026-11-30, afternoon, continued above: with its modules in place, upstream's port woke this Mac four times in five**
(RESEARCH.md, "The test kernels were losing their modules between runs"). The morning's "one in six" was
mostly a fault of the method: the system's `linux-modules-cleanup.service` removed the test kernel's
modules at every regular boot between runs, and four of the five resets were sleeps without them. Corrected
on aurora-silicon/linux#3534 (comment 7280987977, since folded into 7275637589). The reference woke two times in two. One reset of the
PR (12:49) had its modules and is unexplained. As things are left: the stock loader live; the PR's kernel
`s2rpr` installed (notes on) with its modules protected by a drop-in for the cleanup service, not selected;
`results/pr3534-20261130/scripts/trial.sh` runs a round and keeps the series inside test boots. Next, in
order:
- **The protection and the missing check into the tools** (`test-kernel` writes the drop-in and refuses a
  kernel whose module tree is gone; `ref-sleep` needs the running kernel's modules, and a bound `apple_sep`
  that `--xart-writable-ok` doesn't stand in for): being built, `tool/test-kernel-modules`.
- **More of the PR on this Mac, with Corey:** several sleeps in one boot, a lid wake, a longer sleep; a
  reset in any of them read with that boot's log first. Then the row on the PR.
- **The measurement** with the USB-C meter, now that a setup sleeps.
- **The nights** on the new kernel (the alarm modules don't load there; `rtc-apple-pmu` is built in).

**2026-11-30, morning, superseded by the above: after six runs of it, one in six** (RESEARCH.md,
"Upstream's PR on this Mac"). Three of the five resets had notes: each reached the last noted step before the commit (0x7a), two with
nothing tracked left undone and one with its mask not recorded; the SoC reset within about half a minute, before any alarm. Steps 10 to 12
and the commit itself come after that note and are still in the window. Posted on aurora-silicon/linux#3534 (comments
7275637589 and its correction 7278478717, both since replaced by one row in 7275637589), with an offer to read whatever olivergreg wants at the commit.
As things are left: the stock loader back (`boot.bin.stock` is the post-update stock), the test kernel
`s2rpr` installed (masked safe entry only; its last build has the notes on and the `incomplete` note), not
selected; the builds and both aura bundles in `~/.local/share/sleep-drain/pr3534-20261130/`. Next, in order:
- **Wait a day for olivergreg's answer** before more cycles: which chip theirs is (8 or 10 cores), and
  what to read at the commit. Corey restarts the Mac for every run, and each of today's failures cost one.
- **A note right before the commit's write** in the PR's kernel (and one after the last WFI's set-up if
  there is room). It narrows the window: a reset with it shows the code reached the point just before the
  write, not that the write went out; that needs evidence of its own.
- **The differential:** Ante042's reference against the PR, **one sleep per boot for both**, as the six
  PR runs were (each the first of its boot): six boots of the reference. Reliable there and not with the
  PR means something in the PR's sequence on this chip; flaky there too means this Mac. Five in one boot
  would be another test, of repeat sleeps, and changes two things at once. It needs their kernel rebuilt without the 11-27 DRM-name patch (the system's Mesa now looks for
  "aurora"), their bundle, and `test-kernel --safe-only`.
- **More notes, if the answer asks for them:** the notes take five bytes at 0x8308 reliably; what is read
  at the commit is the open question, and the replay's own list (the gate word 0x2922c0044, `PHASE`, the
  cluster words) is where to start.
- The measurement with the USB-C meter waits for a setup that sleeps reliably.

**2026-11-30, before those runs: the next run is upstream's own port** (RESEARCH.md, "Upstream's port, the first try with
aura, and the system update"). olivergreg's draft PR aurora-silicon/linux#3534 sleeps and wakes a J314s
with the stock first stage and aura `main` as the second; the first try here (11-27) used aura's 1.0.0b17
release, which hangs on every wake. This Mac is now on `linux-aurora` 7.3.0.aurora1 with `mesa-aurora`,
still `m1n1-aurora` as the second stage, GRUB as the boot manager. In order:
1. **The PR's head on this Mac:** the kernel at 305ef36c built from the running configuration as a test
   kernel (`7.3.0-s2rpr`), aura built unchanged from its nightly source tag of 11-28 (26c1a85, which has
   the wake fix) with that kernel's device trees as the second stage (`ref-loader`; the old kept stock file
   and its record removed first, since the live stock changed with the update), a safe boot with the sleep
   targets masked (`test-kernel install --safe-masked-only`), then `ref-sleep --upstream check`, and
   `go` with `--xart-writable-ok` (Corey's OK of 11-27). In
   `~/.local/share/sleep-drain/pr3534-20261130/`.
2. **Its row on the PR**, with Corey's OK for the post and no AI attribution: a second J314s, the device
   tree rebuilt into the second stage, what the log shows. Then repeats, a lid wake, a longer sleep.
3. **The measurement** (below) on that setup, with the USB-C meter.
4. `install.sh` on the new kernel: which of the older out-of-tree pieces still build on 7.3 isn't known
   (the alarm modules, `pmp_sleep_release`, `smc-peek`, `e1_hook`); the kernel now has `rtc-apple-pmu`
   built in, which may make the alarm modules unnecessary for the nights.
Not to repeat: a system update handed to Corey without checking what it does to the graphics stack; a
borrowed loader left in place under the regular kernel.

**2026-11-27: the reference sleeps and wakes this Mac** (RESEARCH.md, "The reference on this Mac").
Ante042's kernel branch with their second stage and the *stock* first stage: the mailbox found, one deep
suspend and resume back into the session with the RTC alarm armed for 60 s (about 64 s from the entry's
log line to the wake's; the alarm is the likely wake, the log names no source), in a safe boot with the
enclave's store read-only.
The stock loader is back. The same day olivergreg reported the same working on a J314s as a profile for
upstream's `sleep.c` with stock aura (aurora-silicon/linux#2198). So the entry's question (E2) is answered
by other people's code, and **no further one-way replay run is planned**; `e1-hook/` stays as it is. What
is next, in this order, replacing item 1 below (kept as the record of how it was reached):
- **Told the thread** 2026-11-27 with Corey's OK (aurora-silicon/linux#2198, comment 7218151913): a
  second J314s, the same firmware, their stage 2 with the stock stage 1, the GPU driver's name as the one
  thing that had to change for this distribution's Mesa, and an offer to olivergreg of a second machine.
- **Reliability first, then the measurement; they are two things.**
  - *Reliability checks:* a second and third sleep in one boot and a 15-minute one (`ref-sleep go 900`).
    They give no power figure: `ref-sleep` writes `/sys/power/state` itself, so the systemd hook that
    takes the battery's readings before and after never runs.
  - *The guard for every such boot, from the first `go` until the boot is left, failed attempts and the
    gaps between trials included:* the lid stays open and nothing else may suspend (the idle timer's
    suspend switched off for the session). Enabling the reference driver selects `deep` by itself, before
    `ref-sleep` reads the mode to put back, so its clean-up leaves `deep` selected and the alarm off: a lid
    close or an idle suspend then would be a deep sleep with no timed wake. To fix in `ref-sleep` before
    the series: the previous mode read before the enable. The guard doesn't rest on that fix.
  - *The measurement,* what the project set out to fix: a deep sleep's power on this Mac against s2idle's
    1.97 W (Ante042: 130 to 170 mW over a night, from battery voltage, since the gauge stops counting at
    those currents). The coulomb counter the nights are compared by can't be assumed to work down there,
    so a method that does comes first. Corey's USB-C power monitor (the Power-Z, OK'd for charger runs on
    2026-11-16) is the candidate: the battery full, the meter in line on the USB-C cable into the Mac, the
    same Mac in deep sleep and in s2idle. What it reads is the charger's DC output into the Mac, for both
    modes; the charger's own draw from the wall isn't in it, and no AC meter is planned. To settle before
    it counts: that a charger left in doesn't wake or dark-wake the reference's sleep, what the meter's
    floor is and what the Mac's own charging circuit takes with the battery full, and how the two sleeps
    are made comparable. A night also needs its own steps: the safe boot keeps everything
    in RAM, and the nights' power-off hook does nothing there.
- **What daily use would take on this Mac**, to put to Corey before any of it is built: the reference
  loader installed for good (every boot through it; a package update's `update-m1n1` writes the stock one
  back), a kernel outside the package manager rebuilt at each update, the enclave's store read-only (no
  Touch ID), and deep sleeps outside a safe boot. Or waiting for the upstream form.
- **The upstream form** is olivergreg's: `sleep-t6000.h` for `sleep.c`, the loader's mailbox from aura.
  This Mac boots through m1n1-aurora, whose stock second stage publishes no mailbox. **Omarchy's own
  repository packages both loaders as alternatives** (`pacman -Si`, from this Mac's package list of
  2026-11-09): `m1n1-aurora` (1.6.1.aurora22 there; 1.6.1.aurora3 installed here) and `aura` ("Aurora
  Silicon bootloader for Apple Silicon", 0.1.0.r20261023, which provides and conflicts with
  `m1n1-aurora`; olivergreg ran 1.0.0b17). So the road to Omarchy is the kernel half merged upstream and
  taken into `linux-aurora`, and the aura package as the loader; which loader Omarchy installs by default
  isn't known here. **A mailbox-capable aura is a prerequisite**, for Omarchy's path and for a trial here:
  the packaged one of that list predates aura's T6000 mailbox (merged 2026-11-13, by Pullfrog's reading
  of aura's history on #137), and with a second stage that lacks it the kernel says "no
  aurora,s2r-mailbox from the boot object: no deep sleep" and offers none. **Corey moved the testing
  there on 2026-11-27** ("if aura has already been selected as the next gen bootloader then we should
  move our testing there... this machine is a test bench mostly"): olivergreg's branch on this Mac, with
  aura's own release 1.0.0b17 of 11-24 as the second stage (the version olivergreg ran; its prebuilt
  `aura.bin`, checksum verified, handled as an opaque file), by the same one-file swap with the stock
  kept. The archive's own readme says that exact build wasn't boot-tested; the release's published notes
  now record boots of the tagged second stage on a J316s and a J413 (Pullfrog on #137). Unverified is
  what is new here: this J314s, with the stock first stage, and the deep-sleep trial kernel.
  **The bundle is a complete one for that kernel:** `aura.bin`, then the J314s device tree built from the
  trial kernel's own source at 5cad606 (it is the tree that enables the sleep controller node; the
  installed kernel's doesn't, and `test-kernel` drops a package's device trees), with the other M1 Pro
  and Max trees of that build, then U-Boot as `update-m1n1` adds it. `ref-loader build` checks that one
  of the trees names this Mac. Before any suspend
  is asked for there: the test boot has to expose `/chosen/aurora,s2r-mailbox` in its device tree, and
  the kernel's log has to show the driver took it.
  **The suspend guard starts with that boot, not with the first attempt:** this kernel's sleep driver
  makes `deep` the default as it probes, so a lid close or the idle timer could start a deep sleep before
  the mailbox was checked or a wake armed. So the entry for that kernel masks systemd's sleep targets on
  its command line (`systemd.mask=` for `sleep.target`, `suspend.target` and the hibernate ones), which
  leaves only a direct write to `/sys/power/state`, the trial's own, and the lid stays open besides.
  **And it is a safe boot all the same:** the `sleepdrain-safe` hook's read-only root under RAM overlays,
  whatever is decided about the enclave's store. The two are separate protections: the upstream port has
  a reported reset on a wake, and the old sep words protect nothing on that kernel, which ignores them.
  To build with the trial's tool (the mailbox node and the log line, the PMU RTC's alarm armed, then `mem`),
  before any boot of that kernel. In hand, in
  `~/.local/share/sleep-drain/aura-20261127/`: the release, and olivergreg's branch at 5cad606 being
  built from the running configuration with `CONFIG_APPLE_SOC_SLEEP=y` (release `7.3.0-s2rup`). Open with
  Corey: that kernel's `apple_sep` has no `xart_writes` parameter, so the store would be writable in
  those boots as in every regular one (asked 11-27; no boot of it before the answer).

**Next, in this order (as of 2026-11-26):**
1. **Decide how to converge on the reference** (RESEARCH.md, "The `sep_ro=1` run", 2026-11-26). The
   tenth run, the last of the strategy review's ten, had the enclave gated, the SEP's wait bit cleared
   and read back clear, no `a2_pre=1` and no late reads of the four fabric-group words, and ended as
   every run since run A: the light to WD1's marker. 0x2922c0044's bit 2 read clear before and after
   the clear, as in every sample of every run. Read-backs before the commit do say whether a step took
   (the wait bit's clear, the fabric back at 0x333); what is missing is a read that predicts B2's
   progress, and none has been found, so for that a run yields the light and the restart's time.
   Against the reference about eight groups
   of differences are untried (`~/.local/share/sleep-drain/ante042-20261123/diff-vs-recipe.md`): the
   PMP powered off and its request word withdrawn, `ps_late[]`'s fifty or so PMGR words, the memory
   controller's drain, the GPU's firmware and port, the AOP, dispext1, the displays' order against
   `slpa`, and CPU0's work after GO. One a run is not the way. Two ways, put to Corey on 11-26:
   - **The reference itself on this Mac** (Claude's recommendation): Ante042's kernel branch with
     their m1n1, which their notes say sleeps and wakes a J314s daily. It answers whether the entry
     completes on this Mac with code that is known to work, and it is what the fix would be ported
     from. Their driver does nothing without their loader's mailbox, so it needs their m1n1 as the
     second stage: **the boot chain, Corey's decision, given 2026-11-26** ("go ahead": Claude builds
     their m1n1 branch unchanged and swaps `/boot/m1n1/boot.bin` for a first try, the old file kept;
     macOS is bootable on this Mac. Claude writes and changes no m1n1 code).
     **A way back that doesn't boot through the new loader comes first** (Pullfrog on #135): the
     regular kernel boots through that same file, so a loader that fails before GRUB leaves no Linux
     to restore from. Before the swap Corey confirms from macOS that the boot partition mounts
     **writable**: it shows `m1n1/boot.bin`, and a scratch file can be made and removed in `m1n1/`
     beside it (a read-only mount shows the file too, and the copy back would fail); and has the
     restore steps (copy the kept file back) written down outside this Mac. The swap tool refuses
     without that word.
     What their notes say the working setup is, all of it part of that decision
     (`S2R-T600X-NOTES.md`, "Building and booting"):
     - **Stage 2** from their m1n1 branch, **with the device trees of their kernel branch appended**.
       `test-kernel` drops a package's DTBs (the tree comes from the loader's bundle), so a test
       kernel alone doesn't bring theirs.
     - **Stage 1 was not the stock one in any sleep they report:** a thin stage 1 of their own, and
       "I never retested with a full stage 1". Replacing stage 1 is a bigger step than a file on the
       boot partition; a first try keeps the stock one, and a failure then is not a failure of their
       setup.
     - **Ante042's answer of 2026-11-26** (aurora-silicon/linux#2198, comment 7194852258, to the
       follow-up posted that day with the tenth run): nothing has changed, every sleep there still
       runs with the thin stage 1, and whether the stock stage 1 works with their stage 2 they
       can't say; they would start with the thin one (`t600x-s2r-thin-stage1` on their m1n1 fork),
       "so there is only one difference". With the thin stage 1 a 12 MB `boot.bin` hung at boot;
       theirs is about 5.5 MB. Their Mac: iBoot2 iBoot-8422.141.2, stub OS firmware 13.5, **the
       same as this Mac's** (`/proc/device-tree/chosen`, 11-27; this Mac's system firmware 26.6.2,
       stage 1 m1n1 v1.6.1). Their stage 2 is "the branch plus noise" (local edits not kept
       apart). And: no s2idle on that kernel once deep sleep is on (an external display
       coprocessor can die after s2idle, and the entry then refuses). So the bundle here stays
       small (5.5 MB, the six M1 Pro and Max device trees; the one with all 137 was 13.9 MB), and
       in the test boot the lid stays open and nothing else suspends. The first try keeps the
       stock stage 1 all the same: one file, reversible, and a pass would be a pass; a failure
       says nothing against their setup, and the thin stage 1 (installed from macOS recovery, not
       OK'd) would be the next question for Corey.
     - `CONFIG_APPLE_S2R=y`; at boot the driver has to log "apple-s2r: m1n1 mailbox at ..."; then 1
       written to `/sys/module/apple_s2r/parameters/enable` and `deep` to `/sys/power/mem_sleep`.
       **No suspend counts unless the mailbox line and `deep` were seen first.**
     - Their own boot loads `apple_sep` with `xart_writes=0 provision_keybag=0`.
     **Safety, from the first boot of that kernel:** a plain `test-kernel` boot is one-shot, not a
     safe boot: it copies the regular command line, and the regular boot here opens xART for writes
     with its guard off. The reference's `apple_sep` opens the store at probe, with writes and
     provisioning on by default, and a check afterwards can't undo a write. So the reference kernel
     gets **only** a safe entry with `apple_sep.xart_writes=0 apple_sep.provision_keybag=0` on its
     command line (no plain entry is written for it, so no boot of it binds the driver any other
     way, a boot made only to look for the mailbox included), with the hook's read-only root; and
     the bound driver's `diag/xart` reading "disabled" stays a separate check of what the binding
     did, before any suspend. Built 2026-11-26 (`test-kernel install --safe-only`, `ref-loader`,
     `ref-sleep`; none run as root yet). Outside the repo, in
     `~/.local/share/sleep-drain/ref-20261126/`: their m1n1 at 4143b8e built unchanged
     (`m1n1/build/m1n1.bin`), their kernel at 3acb8cf built from the running kernel's
     configuration with `CONFIG_APPLE_S2R=y` (release `7.3.0-s2rref`,
     `linux-s2rref-7.3.0-s2rref.pkg.tar.zst`), and its 137 device trees (`dtbs/`).
     `ref-loader verify-recipe` rebuilt the live stock `boot.bin` byte for byte on this Mac.
     **The order of the first try** (the loader is swapped last, when everything that boots through
     it is in place; Pullfrog on #136): Corey's check from macOS; `install.sh`; the test kernel
     installed safe-only and its entry selected (`test-kernel install --safe-only`, then
     `test-kernel boot s2rref --safe-sepro`); only then the bundle installed
     (`ref-loader install --recovery-checked`), and a restart. If the kernel's install or the
     selection fails, the loader isn't touched. **After any `ref-loader install` that didn't end
     with its "installed:" lines (a refusal, an error, an interruption, no message at all): no
     restart until the live loader is positively known.** What the tool printed doesn't decide
     that; a check does:
     - `ref-loader verify-recipe` passing means the live `boot.bin` is byte for byte what
       `update-m1n1` builds from the installed packages, **as written to the partition**: it syncs
       the boot partition first and fails if the sync does (a match read from memory after a
       failed writeback says nothing about what a restart loads), then reads the file from the
       device, and a match that only the page cache gives is "NOT CONFIRMED" and fails too. So
       only its "confirmed on the partition" match says the stock loader is live, here and after
       each of the recovery steps below. That works even if the install stopped before it
       recorded anything. Then `test-kernel unselect` clears the
       one-shot selection (with it still set, a restart would be the test kernel in its safe boot
       under the stock loader, where its S2R driver finds no mailbox and does nothing).
     - Otherwise the stock goes back first: `pkexec ref-loader restore`, which writes only a
       `boot.bin.stock` that matches the recorded sha256, and then `verify-recipe` has to pass.
       If `restore` refuses (no kept file, no record, or a mismatch), nothing is copied by hand
       from a file that hasn't been checked: the kept file's sha256 is compared first with the one
       `verify-recipe` prints for its rebuilt bundle, and only a match is copied, and the
       destination compared again. With no verified source at all, the distribution's own
       `update-m1n1` (as root, in a regular boot) rebuilds the stock `boot.bin` from the packages,
       and `verify-recipe` is run after it. The prohibition stands until `verify-recipe` passes;
       the copy from macOS (the recovery notes) is for a Mac that was restarted all the same and
       doesn't start Linux.
     In the test boot: `ref-sleep check` (the mailbox line, the store
     read-only), and only then `ref-sleep go`; afterwards `ref-loader restore` (it works from that
     boot) before the next regular boot.
   - **One reference-shaped run from here:** every remaining pre-commit difference made at once in
     the replay. A large build with many new writes (the memory controller's among them), and the
     PMP's power word is on the never-write list: a fresh OK. It would not give a wake either way.
     It matches the reference only up to GO. After GO the first such run would keep what the replay
     does now (the alarm's commands, WD2's bite to 120 s, the `PHASE` read), so that the restart's
     time reads as before; a light that blinks to the marker would then speak for the pre-GO bundle
     only, and the work after GO would be the next thing to drop. Without that work WD2 keeps A2's
     own 30 s and can reset the Mac before WD1's marker, so the old timing classes don't apply to
     such a run: the light's change is its progress signal, and a restart's time says nothing by
     itself. What splits the bundle: a light that starts and then stops before the restart (B2
     reached its tenth SIO word: halve the bundle). A light that never starts is inconclusive
     unless the record places a failure before GO: step 8's own set-up of the light can time out
     and the replay commits all the same.
   - Until that is decided, nothing new is built for a one-way run. `--m1-sep-pg` and `--m1-ll-retn`
     are built and not planned as runs.
   - **The read-only-driver boot works** (`boot --sep-ro`): the enclave gates, the store is shown
     read-only, and the driver itself refuses the fingerprint requests the password prompts make.
     In the steps for Corey: the run's command goes in a terminal in that same boot, on a line of
     its own, and `status` is read by the store's line (`pkexec`, or the other mode's NOT VERIFIED
     shows).
   - Posted 2026-11-24 with Corey's OK, on aurora-silicon/linux#2198 (comment 7130985065): runs 8 and
     9, and two questions for Ante042: how the gate word's bit 2 was seen to follow dispext0's
     handshake (their driver never reads it), and whether a sleep ever went through with the SEP's
     wait armed and no SLEEP. Unanswered on 11-26. The tenth run's result isn't posted.
   - Open asks: malik-na/linux-aurora#77 and omacom/linux-aurora#290 (11-20), unanswered.
   - **After an entry that completes**, the fix is a port: Ante042's t6000 core onto upstream's
     `sleep.c` (their notes map it area by area), and a wake needs the loader's mailbox, which is
     m1n1's or aura's side and not Claude's to write.
   - A second model argued run 9 over on 2026-11-24 (Gemini through its command-line agent, at
     Corey's wish and with the approval override Corey allowed: "you are in charge, it should only
     advise you"). A record, not a procedure: its sandbox mounts the workspace read-write and the
     override approves every tool, so "read only" was the prompt's request and nothing enforced it;
     this tree's `git status` was compared before and after and was unchanged. Before another round,
     its access has to be read-only by the system and not by request (its inputs mounted read-only,
     no credentials for the checkout's remotes in its reach); that isn't set up. Its claims are
     checked against the source before any is taken.
2. Which of 0x6008-0x600e outlast a restart: test values written awake (`run-d-20261118/write-test.py`
   shows the write path), one plain restart, a read. Tell Corey before leaving values in them.
3. The alarm's four registers saved at boot before `sleep-drain-alarm.service` loads the driver, and
   the decoder saying when that driver is bound: until then a run that sets the alarm near needs the
   nights off around it.
4. Upstream, each reply with Corey's OK: aurora-silicon/linux#2198 (the data, the RVBAR reading and
   the follow-up of 11-19 are posted; answers may come), malik-na/linux-aurora#77 and omacom/linux-aurora#290 (the asks of 11-20
   for macOS's commit state), omacom/linux-aurora#351
   with #454 and #504 stacked on it (no maintainer review yet), #290.
5. The nights on the charger (installed 2026-11-19) haven't been seen on the Mac: the log will show
   `pre armed ... ac_online=1` and `post cleared why=on-charger` every 25 minutes of a closed lid.

**As things are left:** the stock loader live and `boot.bin.stock` kept beside it; the test kernel `s2rref` (7.3.0-s2rref, the GPU driver's DRM name patched to "asahi") installed safe-only and not selected; the reference bundle and the builds in `~/.local/share/sleep-drain/ref-20261126/`; the nights on at 25 minutes; `e1_hook.ko` built for 7.2.11-15 from `main`;
`--m1-sep-ro` the latest launcher option (run 2026-11-26; `--m1-ll-retn` and `--m1-sep-pg` built, neither run); the PMU's record bytes all zero; scratch that must outlast
a restart in `~/.local/share/sleep-drain/`.

## Where things stand

- **The drain is not fixed.** s2idle draws about 1.97 W (the aurora14
  baseline, 2026-11-02), and macOS sleeps at about 0.1 W on this machine.
  Device-level changes (radios, USB and PCIe wake, the Wi-Fi link, the display
  PMP requests, the AOP) moved it by little or nothing. The gap is the SoC
  never entering the sleep state macOS uses.
- **Done: timed wakes.** The PMU's RTC alarm wakes J314s from s2idle
  (`rtc-alarm-test/`), so a drain test takes 15 minutes instead of a night.
- **Done: A2.** RESEARCH.md's "Deep sleep: T6000's keys and registers" has the
  details. In short:
  - maralcbr has already traced macOS 15.6.1 going to sleep on a J314s, and
    published the sequence as replay tables in maralcbr/linux. The trace
    itself and the replay's results aren't public.
  - On this Mac, T6000's SMC has the sleep keys (`MBSE`, `MBSW`, `WKTP`,
    `pmVC`). Linux's s2idle moves none of the three it can read; `pmVC`,
    the key macOS writes, wasn't read. `CLSP` reads 0 and `CLWK` doesn't
    move, so the SMC apparently never registers a sleep (inferred).
  - The likely S2R timer is 0x2925c4000, which already reads 1 under Linux.
- **In progress: E2, making the S2R entry complete** (A5). Seventeen one-way runs (RESEARCH.md, "M1
  run 1" to "M1 run 17"). maralcbr's replay with Naeem's M1 recipe takes every core down and commits
  the entry, and the SoC resets instead of sleeping. What's established:
  - The reset is the engine's own watchdog, WD2, which the entry sequence arms at the commit and stops
    only at its end. Moved from 30 s to 120 s, the reset follows it (runs 15 and 16): the entry is
    stuck, not slow. That it isn't a completed entry with a stalled wake is strongly supported, not
    shown: both runs used the one bite, and a later sequence starting about 90 s in would look the
    same (RESEARCH.md, "M1 run 15").
  - The engine's sequences are read in full (the reconfig SRAM, 0x34000 bytes of content) and can't be
    written from Linux (runs 13 and 14). The entry is a pair, A2 and B2. With CPU0 left up to watch,
    A2 waits at its first handshake and B2 at its first poll, an AON status bit nothing here drives
    (run 6). With every core down nothing has seen where the pair stops.
  - Tried, each in a run that reset all the same (the run's number in brackets): every other core and
    both P complexes down before the commit (1, 5), macOS's PMGR quiesce in its place with its waits
    (3; all of them met from run 9 on), the PMP stopped (7), the display off (9), the commit written
    once and the SMC given its AP idle notice (10), SIO's firmware stopped (11), macOS's remaining
    power words (12), the clusters' "up done" flags acked (16), the fabric's p-state back at 3 (17).
  - With WD1 set as a marker and the fabric's p-state back where macOS has it, the restart came at
    90 s (run 17): B2, the second sequence of the entry pair, doesn't reach its op 224 with every core
    down. The stall is at its gate, in the first handshake or in its power-down.
  - A probe read the three coprocessor status words B2 polls in that power-down, in the state the
    recipe leaves (not a one-way run; 2026-11-10): bit 1 read set for all three, the PMP's only once
    it was idled. So those three waits would pass, and they're less likely to be the stall. The Mac
    didn't come back from it (a black screen, the power key), so its log is lost and only its bytes
    are on file: a probe that stops a coprocessor's firmware doesn't resume on this kernel.
  - A look that only reads (2026-11-10) came back, as the probe hadn't, with 98 words read twice: the
    engine's own page, its clock generators and its six gates' enables are all as its wake sequence
    leaves them. Nothing out of place there.
  - The gate test (2026-11-10, run once; the Mac didn't come back, the PMU has the result): with
    all of SIO's subtree off, the gate B2 waits on there (0x28e5a0050) stayed open, and the fabric
    lane above SIO read as macOS has it before the test wrote it. So the lane isn't what holds
    that gate, nothing on SIO's page is, and B2's poll of it (op 140) stands higher as the stall.
  - The six gate words read in the recipe's state, right before the commit (`--m1-gates`, run once,
    2026-11-11; RESEARCH.md, "The gates read's run"): as after Linux's own suspend, 0x28e5a0050 open,
    and the restart at 90 s again. It doesn't place the stall: the recipe leaves SIO's parents and
    SIO_CPU on, and B2 switches them off itself before its poll.
  - B2's own switch-off of SIO's subtree, made by the AP before the commit and put back
    (`--m1-sio-down`, run once, 2026-11-11; RESEARCH.md, "The `sio_down=1` run"): all 42 of B2's
    bit-11 polls met, 0x28e5a0050 still open 100 ms on, the restart at 90 s again. Inconclusive on
    the gate: at least one of the 43 words didn't read all 0, and the record's one bit doesn't say
    whether that was its actual state (then the gate had to stay open) or only an auto field (then
    the subtree was off in power state, but not shown as B2's 0 leaves it). The write-back wasn't
    confirmed either, so the 90 s isn't shown to be the earlier runs' ending.
  - The same run with a record that separates them (`sio_down=1`'s byte in its second form, run once,
    2026-11-11; RESEARCH.md, "The second `sio_down=1` run"): the byte 0xb4. All 43 words off in target
    and actual state, every poll met, bits 27:24 f only in the five words that read f after any
    switch-off (the desk reading held), and 0x28e5a0050 still open: the lead on op 140. One word
    didn't read as found 10 ms after its write-back (which isn't recorded), so the 90 s doesn't
    compare with the earlier runs'.
  - The 22 words B2 writes before its power-downs (0x28e03801c, 0x28e0a0004 to 0x28e0a001c,
    0x28e5b0004 to 0x28e5b0038), read by the look (run once, 2026-11-11; RESEARCH.md, "The second
    look's run"): all as the wake sequence B1 leaves them, awake and after noirq, none at B2's value
    but two. The state B2 starts from is in order there too; the AP's switch-off never had them moved.
  - The M4 Pro's and M4 Max's sleep drivers, read on 2026-11-12 (RESEARCH.md, "The M4 Pro's and M4
    Max's sleep drivers, read"): the same engine and the same opening as B2. Their stalls were each
    a word the engine waited on because of what the kernel left around it: bit 11 latched on a
    power word (a parent off, a bridge armed), a domain the engine raises under a gated parent, a
    core holding the first gate, then the DCS's power-gate mode. A pending wake source holding that
    gate is their stated mechanism, not a stall they report.
  - That reading of B2, done at the desk on 2026-11-12 (RESEARCH.md, "B2 read against the M4
    classes"): B2's order holds against the device tree, nothing it raises sits under an off
    parent, SIO's polls are covered, and the DCS mode the M4 lacked has no counterpart here. One
    thing differs from macOS at the commit: the internal PCIe ports are live (Linux's suspend
    leaves them alone), where macOS has APCIE_GP_SYS idle and gated, and B2 switches that word off
    and polls it. Two working drivers stop those ports before the commit.
  - That run (`--m1-pcie-down`, run once, 2026-11-12; RESEARCH.md, "The `pcie_down=1` run"): the
    byte 0xfd. All five PCIe words went off cleanly with B2's own 0, no bit 11, and their gate,
    0x28e09c34c, closed within 100 ms; the restart still came at 90 s. So PCIe isn't the stall,
    and a gate can close for the AP with the 21 words unmoved, which makes 0x28e5a0050 staying
    open with SIO's subtree off a lead again: B2's op 140.
  - That run (`--m1-sio-steps`, run once, 2026-11-12; RESEARCH.md, "The `sio_steps=1` run"): the
    byte 0xcc. The subtree went off and GPIO's cycle was made, and the gate stayed open: GPIO's
    cycle isn't what it follows. The 22 were written and didn't all read back as B2 writes them
    (which isn't recorded), so the gate staying open after them says nothing yet. The 43 aren't
    shown back, with 100 ms each. Restart at 90 s.
  - `pkexec e1-hook/probe --pre`, run once, 2026-11-13 (RESEARCH.md, "The `pre_test=1` run"): the
    Mac came back, and not one of the 22 took the AP's write (0x28e03801c read as found, no bit
    30; the 21 read as found). So the AP hasn't made B2's ops 8 to 29 in any run, and
    `sio_steps=1`'s gate reading "after the 22" was without them.
  - The sweep of the other projects on 2026-11-13 (RESEARCH.md, "What the other projects have
    since 2026-11-12") put `a2_pre=1` ahead of the test of the engine's two words.
  - `--m1-a2-pre`, run once, 2026-11-14 (RESEARCH.md, "The `a2_pre=1` run";
    `results/a2-pre-20261114/`): the byte 0xff under stage 0x9b, restart at 91 s. All three of
    A2's moves took and settled before the commit, and the ending didn't change; and the five
    clock muxes the table parks didn't all read 0x80100000 (which, and what they read, isn't in
    the bit).
  - `--m1-acc-last`, run once, 2026-11-14 (RESEARCH.md, "The `acc_last=1` run";
    `results/acc-last-20261114/`): the byte 0x20 under stage 0x93, restart at 90 s. The three CPU
    complexes' cluster words written last, the run at its last stage under 5 ms later, and the
    ending unchanged: a limit of T8103's size is unlikely to be it. None of the five muxes read
    0x80100000 in step 8; whether their writes were refused, or took and changed, or read back
    otherwise, isn't recorded.
  - **The strategy review of 2026-11-14/15 changed the order** (RESEARCH.md, "The strategy
    review"; the reports are in `~/.local/share/sleep-drain/strategy-review-20261114/`). What
    isn't known lies after CPU0's last record (whether the last core goes down at all, and what
    the engine does then), and every rung since run 17 looked before it. The one-way mux
    run and the test of the engine's two words are set aside; so is every AP-made rung on B2's
    ops, until a witness shows B2 past its first gate.
  - **Corey's answers, 2026-11-16** (RESEARCH.md, "After the review"): yes to the nights, to PMU
    bytes 0x6008-0x600e, to runs on the charger with a meter, to drafting the questions to upstream
    (each post still needs an OK), and the one-step-a-session rule is lifted. The meter is their
    own POWER-Z C240: a display, no logging, so it's filmed.
  - **Next, in this order** (nothing built yet):
    1. Free, no build. Done 2026-11-16: `inhibit-charge` awake on the charger (it works: the
       battery's current reads 0 within six seconds; not yet shown through a suspend). Open:
       whether the keyboard light survives a plain s2idle; the C240 in line, awake, charge
       inhibited (what its last digit is, how fast the screen follows); macOS's `ioreg` and
       `log show` for its platform sleep and quiesce actions (ten minutes in macOS, Corey's); an
       SMC dump either side of a plain restart, as the control for the diff across a run.
       New 2026-11-18, after aurora-silicon/linux#2075 and Naeem Malik's runs 40 to 43 (RESEARCH.md,
       "Upstream: the two questions posted"): this Mac's side of a diff against macOS's state at
       its commit. From what is here already: B2's own power-downs (the decode) set against the
       94 words that read on awake, 61 of them `apple,always-on` in Linux's tree (the DCS and
       AMCC words, the AFNC and AFI fabric words, PMS, PMP, the ATC commons); then the same
       words in the recipe's state, with the generic look of item 3. macOS's side is asked for
       in both posts; a list that comes back from a hypervisor trace needs Corey's word before
       it's used (the open point on traces in CLAUDE.md).
    2. **Run A done 2026-11-18** (RESEARCH.md, "Run A, the last look"): the restart came at 70 s,
       so it is WD1's and moved with the marker; CPU0's last WFI didn't return; B2 doesn't reach
       its ops 223-224 in 70 s. **Run B done 2026-11-18** (RESEARCH.md, "Run B, the last look with
       a wake"), with the nights off around it: the keyboard blinked for all 70 s, so B2 never
       reached its power-downs (FPWM0 is the tenth word of them); the alarm fired at 20 s and
       nothing followed; CPU0 left no bytes for its timer (that it is powered down stays a
       hypothesis). **B2 is held before its power-downs** (op 1's poll of 0x2922c0044's bit 2,
       op 3's, or the first handshake: not shown which), which is the witness the budget rule
       asked for. So next is what that gate waits on: items 3 and 4 as
       reviewed, and this Mac's side of the diff against macOS's commit state (item 1). To
       weigh at the desk first, not yet a plan: runs 6 to 9 read the gate's words with CPU0
       awake, 1 s and 25 s after the commit (0x2922c0044 bit 2 clear and bit 3 set, 0x2922c0040
       bit 1 set, A2 at its first handshake waiting for HS_A's bit 24), and couldn't say whether
       the awake core was itself what held the gate. Runs A and B now say B2 is held with CPU0
       in its deep WFI too. The same read under today's recipe (every coprocessor stopped, the
       displays off, the fabric up) is new only if a word reads differently from run 6's: bit
       2 set with CPU0 up would take the cores out of the gate; the same bits would say
       nothing more. Either way such a reading is one with CPU0 awake, not the final-WFI stall's
       (Pullfrog on #113). **Built 2026-11-18, to run:** that read, as `run-floor --no-reading
       --m1-gate-look` (RESEARCH.md, "`gate_look=1` as built"): run B's line with one read added,
       1 s after the commit and before CPU0's last WFI, sent to 0x6008-0x600e with bit 3 of the
       first byte. The nights off before it and on after the read, as for run B; the keyboard
       filmed. How it reads: 0x600b's bit 2 set takes the cores out of B2's first poll, and
       0x600a, 0x600c, 0x600d then say how far B2 got with CPU0 up; bit 2 clear and bit 3 set
       again says only that the additions since run 10 didn't open the poll. **Run 2026-11-18**
       (RESEARCH.md, "The gate-look run"): 0x2922c0044 read 0x0b with CPU0 awake: bit 2 still
       clear and bit 3 set, and bits 0 and 1, which nobody had kept, set where awake they are
       clear; HS_B's bit 0 up too. The look's second command, after its power-word reads, didn't
       land. A reading to test before anything is built on it: the three low bits are the three
       CPU complexes' "down" flags (two P complexes off, the E complex up with CPU0 in it), and
       B2's first poll is the last complex's. **Next, to design against the notebook first:**
       the same word read by an observer in another complex after CPU0 and the E complex have
       gone down, as run 2's CPU7 read their power words (`observe=1` is run 2's recipe alone
       today): it would show which bit follows which complex, and whether the E complex's bit
       comes up when CPU0 goes down under today's recipe. No power-word reads after the commit
       in it. **Built 2026-11-18, to run:** `run-floor --no-reading --m1-obs-gate` (RESEARCH.md,
       "`obs_gate=1` as built"): run 3's line with CPU7 reading the gate word, the handshake
       words, PHASE and the four CPU power words after CPU0 and the E complex have gone, and
       again 500 ms later. No alarm in it, so the nights can stay on; the restart comes about
       30 s after the dark screen. 0x0d or 0x0e says a bit per complex with the E complex's at
       bit 2; 0x0b again says the bits don't follow which complexes are down. It is run 3's
       recipe, not today's: what it shows of B2's progress is under that recipe. **Run
       2026-11-18** (RESEARCH.md, "The observer's gate run"): 0x09 with CPU0 and ECPM off, PCPM0
       off and PCPM1 up. Bits 0 and 1 are P complexes 0 and 1, each set when off; bit 2, B2's
       first poll, is not the E complex's power word reading off. What bit 2 is isn't known:
       all three off together, the E complex's in another sense, or nothing of the CPUs'.
       Nor where runs A and B held B2: at op 1, at op 3, or in the first handshake.
       **Next, at the desk first:** (1) which of 0x6008-0x600e outlast a restart: 0x600d and
       0x600e were lost in both runs though their command was acknowledged and awake they take
       a write; test values written awake, one plain restart, a read (the same restart gives
       the SMC control dump); records use 0x6008-0x600c until then. For the gate-look run the
       lost bytes are then no proof of a hang, and none that CPU0 reached its WFI: open. (2) What
       else is in the engine's page next to 0x2922c0044: the whole page read awake by a look
       that returns (item 3), then the words that differ read by the observer, in place of a
       guess at bit 2. (3) The keyboard's light in an observer's run, where a P complex and
       not the E complex is last: whether B2 gets to its power-downs then. Any later run
       that sets the alarm near: the nights off around it, as here, until
       the snapshot below is built.
       To build: the alarm's registers saved before the unit loads the driver, and the
       decoder saying when the driver is bound (its "cleared the enable (new)" line was wrong
       for run A's boot). Still to take: an SMC dump after a plain restart, the control for the
       dumps of 11-16 and 11-18; every dump through `smc-keys redact` before it's committed.
       Built 2026-11-16: `run-floor --no-reading --m1-last-look` (run A), then
       `--m1-last-look-wake` (run B; `e1-hook/kbd-blink` showed the blink awake on 2026-11-18: Corey saw it, five a
       second, and the light came back as it was);
       RESEARCH.md, "`last_look=1` as built", has the bytes and how each ending reads. The
       cluster status words went to item 3: no bytes for them, and a first read under the mask
       could itself end the WFI. Run A first and alone. After run B the PMU alarm has fired and
       its event (0x14c0) stays latched: `m1-crumbs --clear` writes only the alarm's control.
       Whether a latched event holds a wake source up at a later run's commit isn't known, so
       no further one-way run after B until the event has been looked at (the alarm driver of a
       regular boot does clear it at its probe: switching the nights on again after run B's read
       does that; `pmu-alarm` reads it). As planned:
       One rung, "the last look", on run 17's recipe (`--m1-mark`'s, without the later AP-made B2
       steps): CPU0 records, raw, if its last WFI returns (0x2922c0040's bit 1, PHASE, HS_A, HS_B,
       the first of SIO's words still on, then PCIe, ANS, PMP); the cluster status words
       (0x28e09a000 + 4n) read before CPU0's WFI; WD1's marker at 70 s, which is also the second
       count that separates the two readings of 90 s; no idle reading; raw words and one decoder,
       not a verdict byte. Run A: nothing armed, so a return means a pending source. Run B, same
       build: a wake at +20 s (the PMU alarm, or CPU0's timer), and the keyboard light lit before
       the commit (four new writes: fpwm0's power word and the PWM's registers) and filmed at 240
       frames a second. The record may use PMU bytes 0x6008-0x600e (OK'd 2026-11-16), and
       `m1-crumbs` prints the PMU's 0x0201 with every record: B2's op 237-238 writes 1 there, a
       boot shows 2, and on Naeem Malik's M1 the engine's value outlasts the restart. Three
       endings to keep apart (his M1 restarts about 5 s after the release with its engine past
       the gates, under the 13.5 firmware set this Mac boots Linux with too; whether that entry
       finished first isn't shown):
       the marker's time, a restart well before it, dark past it.
    3. (CPU0's RVBAR has a tool of its own since 2026-11-19: `rvbar-look` in a safe boot, one
       command, after aurora-silicon's answer that T6000's isn't locked.)
       One returning batch, in a safe boot: CPU0's RVBAR and its lock bit; 0x2922c0200,
       0x2922c0214, 0x2925c0014; the muxes written, read and restored (in place of the one-way mux
       run); the cluster status words awake.
    4. If runs A and B leave B2 at its first gate: the commit alone from plain s2idle, the alarm
       at 15 s, the look list before and after, then WD2's bite moved and a restart. It returns
       with whole words only if the kernel and the NVMe survive (B2 itself powers the storage
       down if it gets that far): the PMU's bytes carry a summary either way. In a safe boot, and
       no mount of /boot after the commit. cpuidle's "every core down" isn't the recipe's, so only
       an engine that moves is a result; nothing changed places nothing.
    5. The power meter (Corey's C240, filmed; charge inhibited): macOS's own sleep entry and a
       plain s2idle first, then one baseline one-way run on the charger. It says how deep the dark
       stretch gets, not which op. A logging meter only if the C240 shows a level worth resolving.
  - **Budget:** ten one-way runs or three weeks from the first witness run, whichever comes
    first; no run without two outcomes each worth 20%. Then: go on only if a witness has named
    where B2 stops; otherwise write the entry work up for aurora-silicon/linux and stop the runs.
  - **Waiting for a witness to name a place** (not to be built before): a script engine that
    writes; a RAM-only boot that chains runs (feasible, about one rung, but it writes the boot
    partition every cycle and changes "Corey runs every run"); serial code; a `pram` store; the
    macOS kernel extension.
  - **The way back isn't in this plan's power** (RESEARCH.md, same section). To ask, each post
    with Corey's OK: aurora-silicon's maintainers (is the resume mailbox generic or limited to
    T8140 and later; would T6000 data and ops for their sleep core be taken while the entry still
    resets; has their M1 Pro ever returned a core through the RVBAR); omacom's (will linux-aurora
    carry the sleep core and m1n1-aurora a mailbox); maralcbr (how his replay ended). **Posted
    2026-11-18** with Corey's OK: a comment on omacom/linux-aurora#290, which asks maralcbr too,
    and aurora-silicon/linux#2198 (an issue: nobody uses the discussions there for questions).
    Both also ask for macOS's power words at its commit on a T600x. Check both for answers at
    the start of a session; a reply to either still needs Corey's OK. **Answered 2026-11-19**
    on aurora-silicon/linux#2198 (RESEARCH.md, "Answers from aurora-silicon"): nobody has
    macOS's commit state for T600x; the mailbox is whatever the loader publishes, and aura
    publishes it on T6000, whose RVBAR is by that account not locked (to read here: item 3);
    no M1 Pro or Max has come back from a completed entry; and T6000 data is welcome there
    now. **Owed, with Corey's look first:** one comment on #2198 with the entry pair op by op,
    its polls and gates, what each run ruled out and how it was measured.
  - **The nights, beside all of it** (OK'd 2026-11-16: 20 to 30 minutes; since 2026-11-19 a lid
    closed on the charger is armed too, after a night the charger was pulled asleep): suspend,
    then power off after N minutes (the alarm, disarmed on every other way out; the alarm modules loaded at boot
    until #351 merges). Built 2026-11-16 (PR #108: `sleep-drain-off-after`, `sleep-drain-nights`,
    `sleep-drain-alarm.service`). Installed and switched on at 25 minutes on 2026-11-18, after a
    second flat battery (asleep from 11-16 13:59 at 98%). Both seen that day in a trial
    at 2 minutes: a lid close on battery ended in a power-off at the alarm's second, and the next
    boot's unit loaded the drivers (RESEARCH.md, "The nights, switched on"). With it on, regular boots run the alarm test drivers; `off` before a
    night that is meant to be measured. Still wanted, the two numbers nobody has: the draw
    powered off over a night, and lid-open to desktop.
  - **Process, from now:** raw words and one decoder; a generic read-only look that takes an
    address list; the adversarial pass for new writes only; once the module has changed anything
    it restarts, it doesn't fail the suspend; read-only looks at addresses already read cleanly
    in that state may run from the regular boot with /boot unmounted. PLAN.md's Track A still
    carries superseded plans newest-first and contradicts itself in places: to be cut down.
  - **Asked, waiting:** Naeem Malik's commits cite a working deep sleep on T6000 ("a reference
    driver for the M1 Pro"). It wasn't found in public. Corey had the question posted on
    2026-11-14: malik-na/linux-aurora#77 (which driver, whether it wakes again, whether the
    52 ms is T8103's). No reply by 2026-11-18. Check it for an answer at the start of a session;
    a reply there, or reading what he points to, still needs Corey's OK. His own runs go on, on
    the M1 with the 13.5 firmware (`m1power/s2r-rs1-135`, runs 26 to 43 by 11-17: macOS sleeps
    and wakes there through the same commit, and he is setting the state that differs).
  - **Tokens:** the one-step-a-session rule of 2026-11-10 is lifted (Corey, 2026-11-16). What
    stays, as practice: a step that only reads gets Pullfrog and its own targeted checks, not the
    full mutant run; write-ups stay short.

## Picking this up

- Start a fresh session for each step below, and tell it: "read PLAN.md and
  do the next open step". On the other computer, clone CoreyH/sleep-drain:
  CLAUDE.md, this file and RESEARCH.md hold everything. Claude's own notes
  on the MacBook don't travel.
- Every change goes branch → PR → Pullfrog → merge commit. Corey's standing
  OK (2026-11-06): a PR can be merged once the review bots have finished on
  its head commit and nothing they raised is left open. Anything posted
  outside this repo (issues, comments, upstream PRs) still needs Corey's
  explicit OK each time.
- JJRPF/Aurora-DeepIdle: its patches are GPL-2.0 and its DTS changes
  `GPL-2.0+ OR MIT`, per their SPDX lines (JJRPF on DeepIdle#9,
  2026-11-05). Its code may be used under those terms, credited with a
  credit line or a `Co-developed-by:`/`Signed-off-by:` pair.
- Never boot a saved device tree on this Mac (RESEARCH.md, "Testing the
  driver without a new device tree").
- Root goes through pkexec, which needs a healthy Omarchy shell.

State that lives on the MacBook, not in git:
- linux-aurora 7.2.11.aurora15 (2026-11-09 20:17, with a system update; aurora14
  until then: no code this Mac runs changed, RESEARCH.md, "Before the feasibility
  run"). The modules `install.sh` builds are per kernel: it has run again for
  aurora15. m1n1-aurora and uboot-asahi are held back in
  pacman.conf (IgnorePkg). GRUB isn't, but the installed 2:2.16-3 is newer than
  the repo's 2:2.16-1, so pacman leaves it alone.
- `/etc/sleep-drain/radios-off` is set. `install.sh` last ran at 7dc57fd, for aurora15.
- The reconfig SRAM's dump and its decode, on this MacBook only:
  `/var/log/sleep-drain/recfg-peek-20261108T195626-s4/sram-00000.bin` (64 KiB) and
  `~/.local/share/sleep-drain/recfg-decode-20261108/` (the workflow's result at
  its top, its paths still the old scratchpad's; under `run5/decode/`, the walkers
  and listings: `final/logic.txt` defines the B2 op numbers this file and
  RESEARCH.md use). Both stay out of this repo, which is public. On another
  computer, RESEARCH.md's SRAM section is what there is; for the listings, ask
  Corey.
- The design study for the step after the feasibility run, on this MacBook only (it quotes
  dump words): `~/.local/share/sleep-drain/recfg-marker-study-20261109/study.md`.
- The alarm needs the test drivers after every boot:
  `make -C rtc-alarm-test && pkexec rtc-alarm-test/load`, or, once `sleep-drain-nights on` has
  been run, `sleep-drain-alarm.service` loads them at boot (never in a safe boot).
- The RTC was set to the real time on 2026-11-02. It had counted from 1970
  since the battery ran flat, and again from 2026-11-15 (the Mac slept from
  11-14 15:57 at 50% and ran flat overnight) until it was set on 2026-11-16,
  and once more after the flat battery of 11-16 to 11-18 (set 2026-11-18).
- `/etc/sleep-drain/off-after` is 25 (the nights, on since 2026-11-18), so regular boots load
  the alarm drivers.
- `/boot/macos-session/`: macOS 26.6.2's IODeviceTree, `pmset` log and
  battery readings from 2026-10-30.

## Track A: deep sleep (the main track)

What's known is in RESEARCH.md, "Deep sleep: what's known". In short: macOS
powers the CPU cores off and restarts them at a locked reset vector. On the
M2 Pro, its way into sleep is the SMC key `MBSE` = `slpw`, the display
domains off through the PMP, `MBSE` = `slpa`, then AP power 0x201 to the SMC
and the PMP. Nobody has a SoC sleep working under Linux on any Apple Silicon
yet. The blockers are powering cores off and restarting them, the last PMGR
steps, and restarting the DCP and the PMP afterwards.

- [x] **A1. Desk research** into RESEARCH.md (this PR).
- [x] **A2. Read-only groundwork on this Mac** (#14).
  - `smc-peek`, `pmgr-peek`/`pmgr-map` and `sleep-peek` walked the SMC's
    2052 keys and read all 206 PMGR power states, awake and around an alarm
    sleep. That's 1634 key values, plus `MBSE`, `MBSW` and `WKTP`.
  - #281, DeepIdle, Asahi/m1n1 and the Linux/XNU sources were read and
    fact-checked: their sleep-related parts in full, but not DeepIdle's
    awake-idle series or the PSCI RFC's list thread.
  - RESEARCH.md has the keys, the registers and the questions for the
    trace.
- [ ] **A3. The second computer and a test volume.** Corey does this, with
  the session. See "The second computer" below.
- [ ] **A4. Trace macOS going to sleep under the m1n1 hypervisor.** maralcbr
  has traced this already (15.6.1, J314s), so ask for that trace first
  (A6). Then trace only what's missing: RESEARCH.md's nine questions, with
  `trace_smc`, `trace_pmp`, `trace_pmgr` and `trace_spmi`. Expect the Mac to
  hang once the cores power off, as on the M2 Pro. The trace covers the way
  into sleep, not the wake.
  - Before it, two m1n1 tracers need fixing, and Claude won't do that
    (CLAUDE.md: m1n1 is off limits). What's wrong, found 2026-11-05:
    `trace_spmi` doesn't import on any Mac since m1n1 5d6df45b renamed
    `SPMIRegs`, and it looks up `/arm-io/nub-spmi-a0` first. This Mac has
    seven `aapl,spmi` gen-1 controllers: nub-spmi0 and 1, clvr-spmi0-2 and
    aop-spmi0 and 1. `trace_pmgr` has T8103's addresses, including eight
    hooked lanes at 0x200200000, and traces only reg[0] and reg[1] in full.
    T6000 needs reg[2] (power states), reg[7] (wake masks), reg[36] (S2R
    timer) and reg[46]. If A4 happens, Corey fixes them by hand.
  - The guest: maralcbr ran 15.6.1 on M1, which Asahi's guide doesn't list.
    If that holds, it saves hunting for a 14.8.x installer.
  - Exit: T6000's sequence, with the answers to RESEARCH.md's questions,
    compared with maralcbr's tables and DeepIdle's T6020 trace.
- [ ] **A5. Plan the first Linux-side experiments** from A2 and A4, such as
  the SMC handshake from s2idle, and CPU power-down and restart. These can
  hang or crash the Mac, and on the M2 Pro they once corrupted a filesystem.
  Before any of them:
  - a recovery setup: someone at the power key, or a remote hard reset;
  - a read-only or throwaway root;
  - Corey's go-ahead for each experiment.

  The throwaway root works (2026-11-05): `sleep-drain-safe` and
  `safe-boot/` (CLAUDE.md has how it works; `tests/safe_boot_hook_test.py`
  and `tests/safe_boot_save_test.py` pass).
  - **Device-tested** in two safe boots. The first (12:06) had no Wi-Fi:
    Asahi's late hook mounts the vendor firmware tmpfs at
    `/sysroot/usr/lib/firmware/vendor` before ours, and it moved under the
    overlay with root (fixed in #19). The second (12:30), recorded in
    `/var/log/sleep-drain/safe-saved-20261105T123137/`: dm-0 read-only
    (`ro` 1, `blockdev --getro` 1); /, /home and /var/log overlays on
    read-only btrfs mounts; /boot not mounted; the firmware back on top and
    Wi-Fi connected. In both, a file written to /home was gone after the
    restart, and `save`, then `collect`, brought it and the journal back.
  - A Claude session in a safe boot loses its own transcript at the
    restart, so anything it finds goes into a file it `save`s.
  - Still open: the recovery setup (someone at the power key, or
    macvdmtool).

  **The experiment ladder** (drafted 2026-11-05; E0 done). The route is
  maralcbr's published replay, not a trace of our own (Corey's call,
  2026-11-05; m1n1 code is off limits to Claude). Each rung runs in a safe
  boot, with Corey at the power key, and only with his go-ahead for that rung.

  What DeepIdle has already settled on T6020 (DeepIdle#9 reply and
  `docs/status.md`, 2026-11-05), so the ladder skips it:
  - `WKTP` and `slpw` did no harm. `slpa` alone doesn't power the SoC down,
    but the SMC takes the storage away: every NVMe read and write fails,
    `waka` doesn't bring it back, and only a full power-off does (their run
    of 2026-11-04, root read-only after btrfs errors). So `slpa` goes last,
    and a run that sends it ends in a hard reset.
  - Since then (their worklog, 2026-11-05): a second `slpa` run never
    resumed, and the Mac cold-booted about 100 s after entry. Either the SoC
    really went down, or the SMC resets the Mac when the CPUs don't go down
    after `slpa`. In the second case, E1, which keeps the CPUs up, would end
    the same way.
  - Parking every CPU in deep WFI (suspend through their own firmware's
    PSCI) draws 1.365 W against 1.39-1.41 W for s2idle. The gap to macOS
    (0.24 W there) is the SoC staying up, not the cores.
  - Their next step is what macOS does between `slpa` and the power-down.
    For J314s, maralcbr's tables have it: 74 writes after `slpa`, ending
    with the S2R timer (RESEARCH.md, "maralcbr's J314s trace").

  The rungs:
  - [x] **E0, no risk: the safe boot as a baseline.** Done 2026-11-05
    (RESEARCH.md, "E0"): 1978 mW by `avg_mw_cc` in a safe boot with nothing
    attached, against aurora14's 1974 mW; the alarm, the hook, `save` and
    `collect` all worked. A first run with a USB-C dock attached drew
    3233 mW: unplug everything before a run.
  - **E1: the SoC side of macOS's sequence, without the CPUs.** maralcbr's
    keys and PMP request words (their bits 0 and 2), then the 74 post-`slpa`
    writes (bit 3), with the CPUs left running: no CPU power-down. This is
    what's never been measured. Does the SoC power down, and what does it
    draw? It runs where maralcbr's did, at s2idle's `prepare_late`. With no
    resume, the drain comes from the gauge across the reset. Two harmless
    checks come first, each in a safe boot (RESEARCH.md, "Before E1"):
    - [x] **The hook point.** Done 2026-11-06 (RESEARCH.md, "E1's checks and
      E1a"): both runs passed. `prepare_late` comes after the whole noirq
      pass: every device's callbacks, and genpd switching domains off. A
      device callback can't stand in for it. A module's own device runs
      first in each pass, so from its `suspend_noirq`, `slpa` and the PMGR
      writes would come before the other devices' noirq callbacks. Nothing
      here registers s2idle ops, but `s2idle_set_ops` isn't exported, so the
      module finds it by address through a kprobe (lab only, never for
      upstream). Check it with the module built without the replay: at
      `prepare_late` it only logs and reads one SMC key. Run that first with
      `pm_test=platform`, which stops right after `prepare_late` and resumes
      without sleeping, then in an alarm sleep. ftrace's `suspend_resume`
      and `device_pm_callback_end` events show whether it ran after the last
      noirq callback.
    - [x] **The measurement across the reset.** Done 2026-11-06 with V0 and
      V2 (RESEARCH.md, "E1's checks and E1a"): `BQCC` is a charge counter in
      mAh that spans resets, so it replaces `charge_now`; V1 isn't needed.
      The plan as it stood: `charge_counter` restarts at
      every boot, so it can't span the reset. In the next boot it measures
      that boot's own drain, which gets subtracted. `charge_now`, the gauge's
      estimate, is what spans the reset. It re-estimates after one (±25 mAh,
      maralcbr), and here it reads 50-108 mAh off when one end is taken under
      load. So both ends are read the same way, at idle. Validate the method
      in safe boots, with Corey at the power key:
      - V0: three power-key resets and three reboots, from awake. This
        measures the reset's own step. `pkexec sleep-drain-reading v0`
        after each boot runs it, alternating regular and safe boots.
      - V1: two s2idle sleeps of 4 h, each ended by the alarm, then saved
        and reset at once. That boot's `charge_counter` gives the truth.
      - V2: two s2idle sleeps of 4 h, cut by the power key. This is E1's
        exact procedure, and nights work for it. V2 is also E1's control.

      Each run should land within 0.2 W of its truth (for V2, s2idle's
      157 mA, about 2 W). If they do, E1's coarse answer holds even at 2 h: a floor
      near 0.2 W, or s2idle's 2 W. A finer floor needs 8 h runs. If they
      don't, an input-side USB-C meter is the fallback, good for A/B only.

    E1 itself: right before the sleep, `save` the idle reading to the boot
    partition. After `slpa` the NVMe is gone, and the ESP is on it too.
    Then let it run for hours. If the Mac resets on its own about 100 s in,
    as in DeepIdle's second `slpa` run, that's the result; the next boot's
    power-on time shows it.
    - [x] **E1a: the keys and PMP words only** (bits 0 and 2, no post-`slpa`
      writes). Ran 2026-11-06, 46 min: about 162 mA, the same as plain
      s2idle, and no self-reset. Its log was lost with the reset, so whether
      the SMC accepted the keys isn't known yet.
    - [x] **E1a under `pm_test=platform`** (`e1-hook/e1a-platform`): done
      2026-11-07 (RESEARCH.md, "E1's checks and E1a"). The SMC accepted all
      four keys; it still answers after `slpa`; the NVMe is lost until a
      restart; no reset, no freeze. The alarm sleep couldn't run: its
      programs are on the lost disk.
    - [x] **The floor: maralcbr's one-way replay, bits 0-3** (ran
      2026-11-07: the Mac reset itself about 30 s in, very likely the S2R
      entry's watchdog; RESEARCH.md, "The floor"). (`pkexec
      e1-hook/run-floor`: `replay=15 oneway=1`, in maralcbr's
      default order: the 31 watchdog and error-handler writes, the keys and
      PMP words, the other 43 post-`slpa` writes, their 500 ms, then every
      CPU's power-down), in a safe boot, measured with `BQCC` across the
      power-key reset. Does Linux get near macOS's 0.1 W? If it does, the
      sequence is right and the wake path is what's left (the NVMe first).
      If it stays near 1.4-2 W, something before `slpa` is missing. E1b (the
      74 writes with the CPUs up) is skipped: E1a shows nothing powers down
      while they run. Reviewed 2026-11-07: the table is maralcbr's L237-310
      byte for byte, and nothing in it or the PMP words is on the
      never-write list (the module checks again at load). How to read the
      night:
      - Dark until the power key: the replay reached the CPUs' power-down.
        `BQCC` gives the floor. Nothing else can make the Mac sleep with
        `e1_hook` loaded: only the first suspend after its load can replay,
        and any suspend that doesn't replay fails.
      - The keyboard lit, and run-floor's "NO FLOOR" block on the screen:
        no floor.
        The suspend failed, the replay stopped short (it then fails its
        suspend, `-EIO`), or no suspend began within 120 s. The block says
        which, from `suspend_stats` and `e1_hook`'s parameters and log;
        photograph it, then restart.
      - Back in the regular boot instead of dark: a fault, restarted by
        run-floor's `kernel.panic=10`. `BACC` dates it.
  - **E2 onwards: make the S2R entry complete.** The floor's reset about
    30 s in is very likely the entry watchdog's (DeepIdle: the 0x2925c4000
    write is the commit and arms it). Each attempt is quick: a short
    safe-boot run with no reading needed, since a reset about 30 s in means
    "not yet". A Mac that stays dark is a candidate, not a result
    (RESEARCH.md, "The floor"). A breadcrumb just before the commit (a PMU
    scratch write, so with Corey's OK) rules out a hang before it; only a
    low BQCC reading shows the entry completed. In order:
    - [ ] **The quiet commit** (`pkexec e1-hook/run-floor --quiet`,
      `quiet=1`): the floor without maralcbr's 500 ms and its two AFNC
      reads, so the commit is the replay's last MMIO access and every CPU
      powers down right after it (an interrupt, such as a coprocessor's
      message, can still reach any CPU before it masks them). On T8103
      macOS adds only the RTC alarm and the same
      write twice more before its cores go down, and Naeem's tries 26-31
      reset because a last core touched a device after the commit.
    - [x] **The M1 recipe** (run 1, 2026-11-07; RESEARCH.md, "M1 run 1"):
      CPU1-7 parked, released and read off, both P complexes off, nothing
      pending, and still the reset about 31 s after the commit. CPU0 and the E
      complex aren't covered. It was `pkexec e1-hook/run-floor --m1`,
      e1_hook `m1=1`: Naeem's T8103 entry, the
      first to complete from Linux (RESEARCH.md, "The team"), mapped to
      T6000 by function on top of maralcbr's keys and table and the quiet
      commit. e1_hook.c says what each step does and why; in short:
      - After `slpa`, CPU0 masks its interrupts and AIC2's, and parks the
        other CPUs, awake, each with its own interrupt sources off. They
        stay up through the table's 42 writes, as XNU's H13 code (T6000's
        family) keeps them, since 15 of those writes go to the P clusters'
        own blocks.
      - Then each in turn writes its own stop bit in the PMGR's CPU-start
        block and goes down; only a P cluster's last core arms its deep
        sleep (Naeem's fix for a hang, malik-na/linux-aurora 3bbb16ebac56),
        and CPU0 arms its own last. CPU0 checks each core's PMGR power state.
      - Then, as on T8103: the AP wake mask (only the PMU), nub-spmi0's
        interrupts off and acked, the commit three times.
      - Boot stage 0x50 and breadcrumbs in spare PMU scratch bytes (Corey's
        OK, 2026-11-07); `e1-hook/m1-crumbs` reads them at the next boot,
        and `--clear` zeroes them.
      - Left out: the RTC alarm (a PMU write not OK'd yet), WD1's dead-man,
        and three of Naeem's steps with no known T6000 form: the report of
        idle clusters to the PMP, the CPM power gating at pmgr + 0x1c080,
        and the watchdog block's + 0x8008/+ 0x800c.
      - Its risk: DeepIdle's R20 on an M2 Pro wrote the same cluster APSC
        disable as the table, with its other cores parked in WFI; 7 of the 9
        never went down and the Mac hung dark for 28 minutes, with no
        watchdog reset. Here the cores spin through those writes, but a
        run may still hang instead of resetting: Corey at the power key.
      - If it fails, the breadcrumbs show how far it got, at least. Next
        would be the APSC writes moved after the cores' stop (macOS's T6020
        order).
    - [x] **M1 run 2, the observer** (ran 2026-11-07; RESEARCH.md, "M1 run
      2" and "After M1 run 2"): stage 0x6f, every breadcrumb in. CPU0 and
      the E complex went down after the commit too, and WD2, armed by the
      commit with about 30 s, reset the SoC. At CPU7's read after its
      polls (at most about a second after the commit), four soc clusters
      had a power-down pending (EACC, PACC0, PACC1, DISPLAY) and SIO_CPU's
      actual state wasn't off; no wake-status bit was new. It
      was `pkexec e1-hook/run-floor --m1-observe`, e1_hook `observe=1`: run
      1, but CPU7 stays up through the commit, with its stop bit written
      before it (macOS's order), and records what it sees in the OK'd
      breadcrumbs.
      - Its reading: DISPLAY can't finish powering down with Linux's
        display chain on, and macOS waits for it. EACC and PACC0 may only
        have been read too soon. The replay sends 26 of macOS's PMGR
        quiesce writes before `slpw` (maralcbr's lab order, not macOS's),
        makes none of its waits, asks SIO_CPU back on under an off SIO,
        and lowers DCS with the PMP running.
      - Dropped with it: the wdt reg[3] rung (it reads 0, so there's
        nothing to clear), and the prepared answer to "SIO_CPU not off"
        (macOS's read-modify-write would leave it off, which isn't macOS's
        state either).
    - [x] **M1 run 3: the PMGR quiesce in macOS's place** (ran 2026-11-08,
      RESEARCH.md "M1 run 3": stage 0x7f, the reset 30.0-31.6 s after the
      commit, WD2's by every sign; only DISPLAY's and SIO_CPU's waits timed
      out, DCS settled at 5, no hang; EACC and PACC0 first read clear under 5
      ms of the hand-over. e1_hook `pmgr_late=1`,
      `pkexec e1-hook/run-floor --m1-late`; e1_hook.c's
      m1 comment has its breadcrumbs, and `m1-crumbs` decodes them). Run 2's
      recipe, the observer included, with one change: where the table's
      PMGR quiesce goes, and macOS's waits after it. No new write and no
      new PMU byte. Its value is mostly the readout: T6020 ran the same
      steps in macOS's order with waits and still reset.
      - K2 keeps only the five watchdog and error-handler words (entries
        2-6). That is still maralcbr's order, not macOS's; a later rung can
        move them. The other 26 go out in step 5 at their places in the
        table, after `slpa`, with the other cores parked awake.
      - CPU0 then waits as macOS does, up to 10 ms each, and records which
        waits time out: DCS (entries 49-50: its busy bit clear, macOS's
        poll, and, stricter, actual = target), AFR's power state (51),
        ANE0, AFR, DISPLAY and AVEMSR (55, 57, 58, 60), SIO_CPU (61), the
        ClkGen muxes (62-66) and PLL-off (69 and 72: entries 67-69 are one
        setPLLOffMode, and 70-72 look like a second). It also reads PACC0's
        bit 4 just before the commit.
      - CPU7 times EACC's and PACC0's power-downs from the hand-over,
        stopping about 500 ms after ECPM reads off. It records DCS's
        p-state as CPU0 last read it, at the end of its wait after entry 50
        (before the ClkGen park, PLL-off and the commit); nothing reads DCS
        after the commit. It gives up run 2's wdt-page and wake-status
        bytes, which read nothing new.
      - New reads, all of registers macOS polls, or for the load log's
        baseline: the ClkGen muxes, PLL-off, DCS, the fabric's p-state and
        ps_sio.
      - One new risk: DCS now changes before the ClkGen park, in macOS's
        order (runs 1-2 parked the clocks first), so the DRAM p-state may
        really change under the running PMP. A hang there is dark at stage
        0x10, with no watchdog armed: the power key ends it.
      - How to read it:
        - Result (2026-11-08): the expected case, except that SIO_CPU's
          wait timed out too (a case pre-registered below). DCS settled, so
          the trigger for moving the PMP rung up didn't fire, and EACC and
          PACC0 weren't stuck, so the trigger for writing the CPU-cluster
          targets last (since dropped) didn't either.
        - The expected case: a reset at ~30 s with only DISPLAY's wait
          timed out (AFR's power state is already off, so its wait passes),
          and EACC and PACC0 settled. DISPLAY is then the only one of
          macOS's PMGR waits that fails. Next are the alarm, then DISPLAY
          (among the fix rungs below).
        - EACC or PACC0 still pending ~500 ms after their complexes read
          off: a CPU cluster doesn't finish even in macOS's place. Writing
          the CPU-cluster targets last comes up (since dropped: this didn't
          happen); first rule out CPU7's own PACC1.
        - DCS's wait times out, or DCS isn't settled at 5 at the end of its
          wait after entry 50: the DRAM p-state doesn't settle with the PMP
          running, and the PMP rung moves up. There is no reading
          after the commit, on purpose: the ClkGen park and PLL-off come
          first, and on T8103 Naeem found most of the registers where Linux
          and macOS differed at the commit rewritten right after it.
        - SIO_CPU's wait times out: most likely its off parent. ClkGen's or
          PLL-off's: a new lead.
        - Dark past 2 minutes: a candidate. Leave it 30+ minutes, then the
          power key, `m1-crumbs` and a BQCC reading.
        - Dark at stage 0x10: one of step 5's writes or waits stalled, and
          no breadcrumb says which; or raw SPMI failed after 0x10 and the
          entry went on, which the BQCC reading tells apart. Dark at
          0x28-0x58: the stop came in the step that stage names (6-9).
      - A reset with the observer up doesn't rule a change out: CPU7 stays
        up to about 1.5 s after the commit. Any rung whose readout comes
        back clean gets a run without it.
    - The fix rungs after run 3, ranked (RESEARCH.md, "After M1 run 3" and
      "After M1 run 4"): one per run, and each one that moves the replay
      toward macOS's sequence stays in the runs after it, unless Corey picks
      a cumulative rung.
      **The order after the look (2026-11-10; judgment; this is the only place it's kept):** the look
      ran once and came back (RESEARCH.md, "The look's run"). The engine's page, the clock generators
      and the gates' enables are as the wake sequence B1 leaves them; three of B2's six gates read
      closed after Linux's own suspend, and the other three are behind power words B2 switches off
      itself. So the state the entry starts from isn't visibly wrong, and what's left before op 224
      is: the gate (0x2922c0044 bit 2), never read with every core down; A2's three moves, each an
      untimed wait; and B2's polls after its own writes.
      Next, **built and not run: the gate test** (`pkexec e1-hook/probe --gate` in a safe boot;
      `probe=1 look=1 gate=1`; `e1-hook/gate_test.h`; RESEARCH.md, "The gate test as built"; not a
      one-way run, though it may not come back: if the gate closes, SIO's island loses power under
      its running firmware, and the PMU's record is then the result). Two things on file point at
      one of B2's polls. Since run 12 every run has recorded that `ps_words=1`'s last
      group, four power words given macOS's auto floor, "didn't all read back as written" (0x6013 =
      0xdf); which word, and what it read, one bit doesn't say, and nobody followed it up. One of the
      four is AFNC2_LW1 (0x28e580160), the fabric lane that is SIO's parent: macOS has it at
      0x1000030f at sleep entry (auto power-gating with a floor of 0, so it may gate itself once
      nothing below it is on), Linux at 0x1f0000ff (a floor of f). And the look showed that the gate
      word B2 polls after switching SIO's subtree off, 0x28e5a0050, follows what's behind it and still
      reads open after Linux's suspend, with the subtree off but five UARTs. If that gate needs the
      lane to gate itself, and the lane never takes macOS's floor, B2's poll there isn't met.
      The test, after the look's second pass, in the suspend it then fails: the five UARTs := 0x200
      (`ps_words=1`'s value), up to 100 ms for the gate's bit 30; AFNC2_LW1 := 0x1000030f, read back
      at once and for up to 10 ms; the gate again; then all six words written back as found. Every
      word logged in full. What it can show: the gate closing with the subtree off (then this poll
      isn't the stall in this state, and the lane's floor isn't needed for it); closing only once the
      lane has macOS's value; the lane not taking the value, with what it reads; or the gate staying
      open either way, with something else behind it. Each is read in Linux's suspended state, which
      isn't the recipe's (the PMP and SIO's firmware run, the cores are up, macOS's table hasn't gone
      out), so a result here is a lead for the next one-way run, not the stall's location.
      **Run once, 2026-11-10** (RESEARCH.md, "The gate test's run"; `results/gate-20261110/`): the
      gate stayed open through both polls; the lane read 0x1000030f, macOS's value, before the
      test wrote it; the Mac didn't resume (black, a restart by itself at about 30 s), so the PMU's
      record is all there is. The lane lead is closed, and `--gate` is one-way in practice.
      **Run once, 2026-11-11: `gates_mark=1`** (`run-floor --quick --m1-gates`; RESEARCH.md, "The gates
      read's run"): the byte 0xd6, the six gates as after Linux's own suspend (0x28e5a0050, 0x28e09c310
      and 0x28e09c34c open), the lane at macOS's value, the restart at 90 s. The reading planned below
      for an open 0x28e5a0050 was wrong: the recipe leaves ps_sio, UART_P, SPI_P and SIO_CPU on, so the
      gate was bound to read open, and the read says nothing about op 140.
      **Run once, 2026-11-11: `sio_down=1`** (RESEARCH.md, "The `sio_down=1` run"; `results/sio-down-20261111/`):
      the byte 0x96. All 42 bit-11 polls met; 0x28e5a0050 open before and still open 100 ms after the last
      poll; 0x28e5a0064 closed and the other four gates unmoved; "all 43 read 0" not met; the write-back not
      confirmed; the restart at 90 s. Inconclusive by the rule below: bit 3 asked for target, actual state and
      auto fields all 0, and doesn't say which failed, or in which word.
      **Run once, 2026-11-11: `sio_down=1`'s second form** (RESEARCH.md, "The second `sio_down=1` run";
      `results/sio-down-2-20261111/`): the byte 0xb4 under stage 0xbf. The subtree off (all 43 target 0 and
      actual state 0, all polls met), the auto fields code 2, 0x28e5a0050 open 100 ms on; back in auto-enable
      and the gate open again, but not all 43 back in target and actual state within 10 ms; the restart at
      90 s. By the reading below that is the lead on op 140, and the time doesn't compare.
      **Run once, 2026-11-11: the look with 22 more words** (RESEARCH.md, "The second look's run";
      `results/look-2-20261111/`): it came back; no fault; 0x28e03801c = 0x80100100, the seven
      2 2 2 2 3 2 2, the fourteen 2 2 2 2 2 2 2 2 0 0 2 2 1 1, the same awake and after noirq: B1's last
      writes, word for word. That is the third reading below, settled against the listing: the words
      are selects that B0 and B2 set to 1 and B1 sets back, and Linux leaves them at B1's. So nothing
      is wrong before B2 starts, and the first reading's next step stands, widened from the fourteen
      to all of ops 8 to 29.
      **Next, before any build: the desk step** (2026-11-12, after the M4 drivers; RESEARCH.md, "The
      M4 Pro's and M4 Max's sleep drivers, read"). From the local B2 listing, the look's two records
      and the recipe's writes (`e1_hook.c`), with no run:
      1. Every power word B2 writes before op 224 and polls for bit 11: in the recipe's state at the
         commit, is its parent on, are its children off, and has the recipe itself written it
         (`ps_words=1`, `sio_on=1`, the table) in an order that could latch bit 11? On M4 that bit is
         a latch (parent off, bridge armed), not only "busy".
      2. Every domain B2 raises and waits for (GPIO first, SIO_CPU, any other): its parent chain at
         the commit. A parent at 0x1000030f with nothing on below it gates itself (the M4 Pro's
         ATC stall; AFNC2_LW1 reads that here).
      3. The first gate (0x2922c0040 bit 1, then 0x2922c0044 bits 2 and 3): on M4 it is the AP
         partition, held there by a core short of its last WFI. Their driver adds that a pending
         wake source the masks let through would hold it too (a mechanism it states and checks for,
         not a stall it reports): the recipe's wake mask and what is pending at the commit, read
         as a question.
      4. What comes after B2 if it gets through: the DCS's dynamic power-gate mode (+ 0x20 bits 8
         and 12), which Linux never sets on M4; whether T6000's DCS has it is a read.
      **Done, 2026-11-12, no run** (RESEARCH.md, "B2 read against the M4 classes"). 1: B2's order
      holds against the device tree; SIO's 42 polls are covered; of the other seven polled words the
      recipe writes one, APCIE_GP_SYS, and its ports are live at the commit where macOS has it idle
      and gated. 2: nothing B2 raises sits under an off or self-gated parent. 3: nothing new can be
      read; the inferred wake-status words (0x292004024) showed no new bit in run 2, and nothing
      rules a wake source out with every core down. 4: no counterpart to add; Linux has the 16 DCS words in auto mode already.
      **Run once, 2026-11-12: `pcie_down=1` on `--m1-gates`' rung** (RESEARCH.md, "The
      `pcie_down=1` run"; `results/pcie-down-20261112/`): the byte 0xfd, the third outcome below
      with one thing more: the gate 0x28e09c34c closed within 100 ms, where it was expected open.
      So a gate closes for the AP with the 21 words unmoved, and 0x28e5a0050's staying open with
      SIO's subtree off is a lead on op 140 again. As it was planned:
      (`run-floor --m1-pcie-down`; RESEARCH.md, "`pcie_down=1` as built";
      no `sio_down=1` in it, so that the restart's time compares with `--m1-gates`'). In step 8,
      right before the commit, CPU0 makes B2's ops 141 to 148 in B2's order and leaves them:
      0 to APCIE_ST_SYS, APCIE_ST1_SYS and APCIE_GP_SYS (0x28e0802e8, 0x28e0802f0, 0x28e080320),
      each then polled for bit 11 clear as B2 polls it; then 0 to APCIE_ST and APCIE_GP
      (0x28e080148, 0x28e080150). Nothing is written back and no PCIe register is touched after:
      the M4 Pro's driver notes a bus hang from touching a port's windows with its domain off.
      Recorded: APCIE_GP_SYS as found (actual state, bit 11, bits 27:24), each word's bit 11 and
      actual state after its 0, APCIE_GP's actual state, and 0x28e09c34c's bit 30 (expected open
      whatever happens, if the 21 words are its mode). New writes, so one adversarial pass.
      - **APCIE_GP_SYS not off and idle at the last read before the commit** (bit 11 still set, or
        its state still up): a lead on B2's op 146, the M4's latch by the look of it, not proof
        (the AP's 100 ms isn't the engine's wait). With the restart at 90 s, the ports' stop before
        the 0, as T8140's and the M4 Pro's drivers make it (aurora's `pcie-apple.c` has this chip's
        port registers), is the build. At 120 s it cleared later and B2 got through all the same.
      - **All off, no bit 11, and the restart at 120 s:** B2 got past op 224 for the first time, and
        PCIe was what held it. WD2 ends the run then, and what's after B2 is next.
      - **All off, no bit 11, and the restart at 90 s:** B2's PCIe step passes as the AP makes it,
        and the stall is elsewhere. Then `pre=1`.
      As built: B2's plain 0, since that is what B2's own write meets (the M4 Pro's driver clears
      auto-enable and the bridge bits by hand first); the byte at 0x6016, sent after the three
      `_SYS` words and again after the gate, under stages 0x1d, 0x1f and 0x1e. The sweep's cheap
      rider below isn't in it: it would be four more reads in a block no run here has mapped.
      **Next, not built: the 22 again on `probe --pre`, after B2's two writes before them.** The
      `pre_test=1` run (2026-11-13) found all 22 closed to the AP's write in Linux's state. In
      b2.lst (local), B2's ops before op 8 are: poll 0x2922c0044 bit 2 set, a delay, poll bit 3
      clear, **0x2922c0008 := 0 and 0x2922c0040 := 0**, poll 0x2922c0040 bit 1 clear, a delay;
      then the 22. B1's last write is 0x2922c0008 := 1. The looks read 0x2922c0008 = 1,
      0x2922c0040 = 3, 0x2922c0044 = 8. So the build: after the look, read those three; write
      0x2922c0008 := 0, read the 22's writability (one select, written and read back, is enough
      to tell); if still closed, 0x2922c0040 := 0 as well and again; then the 22 as `pre_test=1`
      has them; everything back in reverse (the 22, 0x2922c0040, 0x2922c0008 := 1 last, as B1).
      New writes: two words of the engine's own page, which no run has written, in a state meant
      to come back: one adversarial pass, and one-way all the same. To settle in the build: what
      0x2922c0040's bits are (a gate word the position runs read; B2 opens on 0x2922c0044), and
      whether writing them with the cores up is something to try at all before `a2_pre=1`; if
      the desk says no, `a2_pre=1` (below) is next instead.
      **From the sweep of 2026-11-13** (RESEARCH.md, "What the other projects have since
      2026-11-12"), for that desk check. Whether the clock word's page takes the AP's writes
      isn't known: the recipe's mux parks there are only waited on for bit 30 clear, which they
      read awake, so no record shows one taking; the next one-way run reads the five after the
      table. DeepIdle's trace of macOS writing "nothing but the timer" is of another block
      (T6000's 0x2925c0000), so it doesn't say whether macOS's AP writes these two words. And as
      a judgment: DeepIdle's replays of the AP's writes changed nothing as far as they're
      confirmed (the last two aren't), and the M4 drivers say the engine waits on the other
      cores' last WFI, so `a2_pre=1`, three of A2's waits in one run, goes before this, which
      needs two runs for one of B2's polls.
      - **The 22 take once one of the two is 0:** then `sio_steps=1` again with that write (and
        its write-back) around the 22, and its gate reading means what it was built to mean.
      - **Still closed:** the 22 can't be made from the AP; op 140 can't be asked there. Then
        `a2_pre=1`.
      **Built and run: the 22 by themselves, `pkexec e1-hook/probe --pre`**
      (`pre_test=1`; `e1-hook/pre_test.h`; RESEARCH.md, "`pre_test=1` as built", which has what
      the build settled: the gate words and both pages' + 0 words are read beside the 22, the
      write-back is in B1's order, the record is two bits a word). After the run,
      `pkexec e1-hook/m1-crumbs` reads the record whether or not the Mac came back; the outcomes
      below are its "so:" lines. As planned: the `sio_steps=1` run (below; byte 0xcc) left two "which word" questions its one
      byte couldn't hold. This asks the first where the record has room: after the look that
      follows noirq, with nothing stopped, CPU0 writes B2's ops 8 to 29 (0x28e03801c :=
      0x80101100; 1 to the seven; 1 to the fourteen, B2's order), reads each back at once and
      again after B2-like waits (0x28e03801c for bit 30, up to 100 ms and then once more later),
      logs all 22 values, packs "reads as written" for each into the probe's free PMU bytes
      (0x6005, 0x6011 to 0x6016), writes all 22 back as found, reads them again, and fails the
      suspend as the look does. New: the same 22 writes in a state meant to come back, and their
      write-back, so one adversarial pass; treat it as one-way all the same (the gate test didn't
      come back). To settle in the build: whether the gate words and the page's + 0 word
      (0x28e5b0000, which B0 and B1 write 0x2000000 and nothing here has read) are read beside
      them; the order of the write-back (B1's: the clock word first, the 21 near its end).
      - **All 22 take, bit 30 clears:** then in the run it was the recipe's state that differed
        (cores parked, firmware stopped). `sio_steps=1` again with a byte that names the group
        and what came back, or the 22 before the switch-off as B2 has them.
      - **Bit 30 of 0x28e03801c stays set:** that word can't be moved with a core up. Then
        `sio_steps=1` without it, the 21 alone, and its bit 4 means the 21.
      - **Some of the 21 don't read 1:** which, and what they read, against the gate entries
        beside them: a setting the AP can't make is one B2 makes with every core down, and op
        140 can't be asked from the AP. Then `a2_pre=1`.
      Also open from that run: which of the 43 doesn't read as found after its write-back (the
      candidate is SIO_CPU, found with actual state 4 under its firmware), for the next build on
      the `sio_steps=1` rung to record by place, as `sio_down=1`'s byte does.
      **Built and run: `sio_steps=1`** (`--m1-sio-steps`; RESEARCH.md, "`sio_steps=1` as
      built" and "The `sio_steps=1` run"), which is the build planned here as `pre=1` in stages. Settled in it: GPIO's cycle
      goes inside the switch-off, where B2 has it (the switch-off alone has been read twice); the
      22 go in after the switch-off, so the gate can be read between; the 43 go back, GPIO and the
      22 stay as B2 writes them. After the run:
      - **0xed (closed with GPIO's cycle) or 0xfe (closed once the 22 were in):** op 140 is
        cleared as far as the AP can clear it. Then `a2_pre=1`. If the restart came later than
        90 s, that is the bigger finding, and what's after B2's op 224 is next.
      - **0xfc (open throughout):** neither is what the gate follows, as the AP can make them.
        Then what else is behind that gate (the other words of SIO's page that Linux leaves on,
        read at the commit), or one pass in B2's own order, the 22 first.
      - **A stop in one of the 22's groups** (stage 0x95, the byte's first layout): that group
        is left out, or made last, in a second run.
      The plan as it stood: after the PCIe run the 22 words are no longer the likeliest thing behind
      0x28e5a0050, and B2's cycle of GPIO (its ops 47 and 90: 0x28e080120 := 0x8000000f, then 0,
      made inside its switch-off of SIO's subtree; GPIO's parents are PMS and SIO) is the other
      thing B2 does there that the AP hasn't. One run can ask both, a reading of the gate after
      each: the subtree off as now and the gate read (open, twice so far); then GPIO's cycle and
      the gate; then the 22 words and the gate. The first stage at which it reads closed names
      what it follows. To settle in the build: whether GPIO's cycle has to come before the
      subtree's 0, where B2 has its raise (then the first stage can't be read apart from it), and
      what goes back before the commit. The 22 words' part, as it was planned:
      In step 8, before the switch-off, CPU0 makes B2's ops 8 to 29 in B2's order: 0x28e03801c :=
      0x80101100, 1 to the seven, 1 to the fourteen (B2's order there is 4, c, 10, 14, 8, 18 and on).
      Each read back; then the switch-off and the gate's poll as now. The gate's reading says whether
      those moves are what lets 0x28e5a0050 close.
      - **Closed:** the AP's state can close the gate once the 22 are moved, so op 140 is cleared as
        far as the AP can clear it, and the same writes may belong in the recipe before the commit.
        Then `a2_pre=1`.
      - **Still open:** the 22 aren't what holds it. Then B2's GPIO cycle on this rung, or `a2_pre=1`.
      - **CPU0 doesn't get through a group** (some of the 21 may select a clock a running core needs;
        the engine moves them with every core down): a mark before each of the three groups names
        it, and WD1's marker restarts the Mac at 90 s. Then that group is left out, or made last.
      To settle in the build: whether to write all 22 at once (my lean: yes, a group to a mark, since
      a run of Corey's is the scarce thing) or the fourteen beside the gate's page first; what goes
      back before the commit (B2 writes the same values itself, so the 22 could stay; the 43 power
      words may not come back up with their selects at 1, which argues for putting the 22 back
      first, or for not writing the 43 back at all); and the two points below about the write-back.
      The record needs the read-backs of the 22 as well as the gate: 0x28e03801c has a pending bit
      (30) that B1 polls, so the write isn't done until it clears.
      **From the sweep of 2026-11-12** (RESEARCH.md, "What the other projects have since
      2026-11-10"), two things for whoever builds next. Never read 0x2925c8000 and up: on T6020 those
      pages of the same block hang the reader. And a cheap rider for any run or look: T6000's
      0x2925c0014, 0x2925c0100, 0x2925c4008 and 0x2925c400c at rest (T6020 has 3, 8, 0x00010000 and 0,
      and they step at the commit), which would say whether DeepIdle's readings carry over to this
      chip. M4 Pro and Max entries now complete under aura (aurora-silicon/linux#1477, #1664); their
      drivers' order of steps may name something T6000's recipe lacks, and reading them is Corey's
      call (as Naeem's driver was).
      The plan for the look as it stood, **built and run.** The run, Corey's: restart into a safe boot (`pkexec
      sleep-drain-safe boot`, then restart), `make -C e1-hook`, `pkexec e1-hook/probe --look`; the charger
      may stay in. It should come back as the first look did: photograph the block, restart normally,
      then `e1-hook/m1-crumbs`, `pkexec e1-hook/m1-crumbs --clear` and `pkexec sleep-drain-safe collect`.
      New in this run: the 22 reads, the last two pages for the first time. If one faults, the Mac goes
      down at the load (a frozen or panic screen, since this launcher sets no `kernel.panic`: the power
      key), nothing is saved, and `m1-crumbs` after the restart reads 0x19 or 0x1a at 0x6010: the page.
      As planned: the local B2 listing shows what the AP's switch-off left out: before the first
      handshake B2 writes 0x28e03801c := 0x80101100 (op 8), 1 to 0x28e0a0004, 8, c, 10, 14, 18 and 1c (ops
      9 to 15) and 1 to the fourteen words 0x28e5b0004 to 0x28e5b0038 (ops 16 to 29). B0, a wake sequence,
      writes the same 21. They sit in the pages after the two gate pages, and nothing has read them. The
      look maps both pages (they're outside Linux's PMGR windows), reads the 22 awake at the load and after
      noirq, and logs them in full with the rest. A read that faults there is what the look's marks are for.
      Reading it:
      - **Some of the fourteen at 0x28e5b0004 don't read 1:** a state B2 sets and Linux doesn't have. Next,
        on the `sio_down=1` rung: CPU0 writes B2's 1s there before the switch-off (new writes: an
        adversarial pass), and the gate's reading says whether that's what lets it close. If it closes, the
        same writes belong in the recipe before the commit, whatever B2 then does itself.
      - **All 22 read as B2 writes them:** not the difference. Then B2's GPIO cycle on this rung
        (0x28e080120 := 0x8000000f, then 0, its bit 11 polled; GPIO already reads off after Linux's
        suspend, so it's the cycle that's new), or `a2_pre=1`, below.
      - **They read something that isn't 0 or 1,** or change across noirq: read against B0's and B1's
        writes to the same pages in the local listing before choosing.
      Two things to settle while building the next one-way run, whichever it is: the write-back's wait
      (10 ms isn't enough for one word; B2's own polls allow about 100 ms, and the record could name the
      word), and whether the rung should keep writing the 43 back at all once the gate's question is
      answered.
      The plan for the second form as it stood, **built and run:** (the same command,
      `pkexec e1-hook/run-floor --quick --m1-sio-down`, in a safe boot, on battery, nothing attached;
      `e1-hook/sio_down.h`; RESEARCH.md, "The record laid out again"). No new write: the 86 as before, or none
      at all if 0x28e5a0050 reads closed before the first one. The desk check that came first: of the 43 only
      SIO, SIO_CPU and SIO_SPMI0-2 have an auto field, and their bits 27:24 read f whenever auto-enable is
      clear, whatever was written (they follow the actual state under auto-enable). So the byte asks for what
      can be met, in two layouts:
      - **the subtree went off** (all 43 target 0 and actual state 0, every poll met): the gate; the auto
        fields as a code (3 all 0; 2 auto-enable clear and f only in those five; 1 something else in bits
        27:24; 0 an auto-enable still set); and three bits for what came back (target and actual state;
        auto-enable; the gate open again);
      - **it didn't:** the place in B2's order of the first word that stayed up, or 62 for a poll unmet, or 63
        for the gate closed before (nothing written).
      The stages are the second form's own (0xbd, then 0xbf or 0xbe; the first run's were 0xba, 0xbc, 0xbb).
      Expected if the subtree goes off and comes back: stage 0xbf, and 0xbc at 0x6016 (the gate open) or 0xbd
      (closed).
      Reading it (`m1-crumbs` says the same):
      - **Code 3 or 2, the gate open:** the lead on op 140 the first run couldn't give. Next, built on this
        rung: GPIO's power word added to the switch-off (B2 cycles it around this: 0x28e080120 := 0x8000000f,
        then 0), one thing a run.
      - **Code 3 or 2, the gate closed:** op 140 is cleared as far as the AP's state can clear it. Next,
        `a2_pre=1` (below). If the restart then comes later than 90 s, SIO's island was power-cycled before
        the commit, which no run has had, and that is the lead.
      - Code 2 is taken as "as B2's 0 leaves them" because the run writes B2's literal to B2's words, and
        said as that beside the verdict. If Pullfrog or a later reading doesn't accept it, the fallback is
        the plan as it stood: what the field reads, word by word, before GPIO or `a2_pre=1`.
      - **Code 1 or 0:** no verdict on the gate (a state between Linux's switch-off and B2's: Pullfrog on
        #85). Next is which word, and what it reads: a run that records that word's top byte.
      - **A place, 0 to 42:** that word stayed up after a 0, named. What holds it is the lead; the gate's
        reading isn't kept. **62 or 63:** a lead of its own (a poll B2 waits for, unmet with a core up;
        something else differs in this run).
      - Either verdict is the AP's state before the commit, not B2's at op 140 (Pullfrog on #83).
      - The restart's time compares with the earlier runs' only if bits 3, 4 and 5 are set (the words back
        in target and actual state and in auto-enable, the gate open again). In the place layout nothing says
        what came back.
      The plan for `sio_down=1` as it stood, **built and run:** (`pkexec e1-hook/run-floor --quick --m1-sio-down` in a safe
      boot, on battery, nothing attached; `e1-hook/sio_down.h`; RESEARCH.md, "`sio_down=1` as built"). On
      `--m1-gates`' recipe, in step 8 where its reads were, CPU0 writes 0 to the 43 power words of SIO's subtree
      (0x28e580180 to 0x28e5802d0) in B2's order and groups, polls each for bit 11 as B2 does, polls 0x28e5a0064
      and 0x28e5a0050 for bit 30 (up to 100 ms each), sends a byte to 0x6016, writes all 43 back as found and
      sends the byte again with whether they read as found. New writes: those 43 words, 0 and back. Settled
      when building: the words go back before the commit, since B2's own raise of SIO_CPU would otherwise wait
      under an off parent (run 3) and the restart's time would stop comparing; B2's GPIO cycle and its raise of
      SIO_CPU aren't made. Stages 0xba, then 0xbc or 0xbb. Reading it, with every poll met, all 43 off and the
      gate open before (else inconclusive; `m1-crumbs` says which):
      - **Closed:** the gate can close in the recipe's state, so op 140 is less likely the stall. Restart at
        90 s again: `a2_pre=1` is next. Restart later: SIO's island was power-cycled before the commit, which
        no run has had, and that is the lead.
      - **Open:** a lead on op 140, stronger than the gate test's. Next, the same rung with one more thing
        off, GPIO's power word first (B2 cycles it around this: 0x28e080120 := 0x8000000f, then 0), one
        thing a run.
      - Either is an observation in the AP's state before the commit, not B2's at op 140 (Pullfrog on #83):
        the cores are up, A2's DCS and fabric moves haven't been made, B2's own raises haven't either, and
        what B2's 255-try poll does at its end isn't known.
      - Bit 5 of the byte clear (the write-back not confirmed): the ending doesn't compare with `--m1-gates`'.
        Stage 0xba with 0x6016 at 0: the run stopped in the switch-off.
      The plan for `gates_mark=1` as it stood: on
      `--m1-mark`'s recipe, after its last step and right before the commit, CPU0 reads
      0x28e5a0050, 0x28e5a0064, 0x28e5a030c, 0x28e09c310, 0x28e09c338 and 0x28e09c34c and leaves
      their bit 30s in one byte of the PMU's scratch, with the lane's word packed beside it if a
      byte is free. No register is written, so it needs Pullfrog and no adversarial pass. If
      0x28e5a0050 reads open there too, B2's op 140 is the stall's likeliest place and what holds
      that gate is the question; if it reads closed, this poll is cleared and `a2_pre=1` is next.
      **Run once, 2026-11-14: `acc_last=1`** (RESEARCH.md, "The `acc_last=1` run";
      `results/acc-last-20261114/`): the byte 0x20, restart at 90 s: the second outcome below
      (code 1), and none of the muxes' bits. As it was handed over (`--m1-acc-last`;
      `e1-hook/acc_last.h`; RESEARCH.md, "`acc_last=1` as built"). The run, Corey's: restart into a safe boot (`pkexec
      sleep-drain-safe boot`, then restart), on battery, `make -C e1-hook`, `pkexec
      e1-hook/run-floor --quick --m1-acc-last`. New in this run: three of the recipe's writes (the
      CPU clusters' power words) move from the middle of the sequence to right before the commit,
      and the run times itself from there; before that it reads the five clock muxes one by one.
      No new register and no new value. It should go dark and then restart: at about 90 s as
      before, or at about 120 s, or at 150 s or more, or not at all (give it five minutes, then
      hold the power key). After the restart: `e1-hook/m1-crumbs`, `pkexec e1-hook/m1-crumbs
      --clear`, `pkexec sleep-drain-safe collect`. What the record then says:
      - **A restart at about 120 s, at 150 s or more, or none:** B2 got past its op 224: the
        place of the cluster words is what the runs lacked. The finding; the wake is next.
      - **90 s, the time's code 1 to 3:** written under 20 ms before the run's last stage, and
        the pair still stops: a limit of T8103's size is unlikely to be it. Next what opens the 22.
      - **90 s, the code 4, 5 or 6, or stage 0x92:** the run wasn't shown under T8103's 52 ms (4,
        under 50 ms, is too close: the tail after the last stage isn't timed), or CPU0 didn't go
        down: the limit is untested. The wait for WD2's arming is cut from CPU0's way to its WFI,
        and the run made again. This is a real possibility: how fast the engine arms WD2 isn't
        known beyond the 300 ms bound.
      - **An ending that changes** shows the three writes' place matters, not yet that it's the
        time: they now also follow the table's later entries, the power words and the stop
        requests. Splitting the two is the run after.
      - **A wait unmet in step 5 (0x6006 not 0), or a stop before stage 0x91:** the table's later
        entries mind the cluster words not having been written: the order matters on T6000, and
        the three go back to their place with only the steps after them shortened.
      - **The muxes' five bits:** which parks took. None: the page refuses the AP in the recipe's
        state, as 0x28e03801c did, and what opens it is the question the 22 already ask.
      **Run once, 2026-11-14: `a2_pre=1`** (RESEARCH.md, "The `a2_pre=1` run";
      `results/a2-pre-20261114/`): the byte 0xff, restart at 91 s: the first and the fourth
      outcome below at once (all three took and settled; bit 0 set). As it was handed over
      (`--m1-a2-pre`; `e1-hook/a2_pre.h`; RESEARCH.md, "`a2_pre=1` as built"). The run, Corey's: restart into a safe boot (`pkexec sleep-drain-safe boot`, then
      restart), on battery, `make -C e1-hook`, `pkexec e1-hook/run-floor --quick --m1-a2-pre`.
      New in this run: right before the commit CPU0 reads the five clock muxes the table parked
      and then writes three p-state words as the engine's A2 would (DCS := 2, the fabric := 2,
      0x28e20c400 := 0), leaving them. It should end as the last runs did, dark and then a
      restart at about 90 s; a restart at about 120 s would be the finding. If the screen freezes
      or the restart comes within about 10 s, a move didn't go through, and the record says which.
      After the restart: `e1-hook/m1-crumbs`, `pkexec e1-hook/m1-crumbs --clear`, `pkexec
      sleep-drain-safe collect`. What the byte at 0x6016 then says:
      - **0xfe, restart at 90 s:** all three took and settled and the pair still stops: A2's own
        waits are less likely. Next the engine's two words (above), or the heavier instruments
        below.
      - **A restart at about 120 s:** B2 got past its op 224 with A2's moves made first: the
        bigger finding, and which of the three did it is the next run.
      - **A move took and didn't settle:** a candidate for where A2 waits; next that word alone,
        with a longer bound, and what holds it (the PMP for DCS).
      - **None took (0x80), or bit 0 set (the muxes didn't all read parked):** the AP's writes
        don't all land there in the recipe's state. The bit doesn't say which mux or what it
        read (T8140's SoC refuses one of its three, on macOS too), so the next run reads them
        out before anything is concluded about the recipe.
      - **The byte stops short at stage 0x99:** CPU0 didn't come through the next move with a
        core running, or one of the byte's own commands failed and the run went on unrecorded;
        the restart's time doesn't tell them apart. A second run with that move left out does.
      As planned, before the build: On `--m1-mark`'s recipe,
      after macOS's table and before the commit, CPU0 does what A2 does inside the first handshake, in
      A2's order: DCS := 2 (0x28e20c800, from the 5 the table leaves) and a bounded wait for it to
      settle; the fabric := 2 (0x28e20c000, from 3); 0x28e20c400 := 0 (from 0x222). A mark before each
      and the outcome of each in the record; then the commit as ever, and the marker. What it can
      show: all three settling, with the restart still at 90 s, makes A2's steps less likely (the
      engine then finds them made); a move that doesn't settle within the AP's bound, with CPU0 and
      the other cores still up, is an observation about that state and a candidate to look into, not
      proof that A2 waits there for ever: A2 makes the moves later, with every core down, and waits
      with no bound (Pullfrog on #79); CPU0 not surviving one of them (the mark says which; WD1
      restarts the Mac at 90 s) would say that move can't be made with a core running, and no more.
      New writes: those three words, with values no run has written (the fabric's 2 where
      `fabric_up=1` writes 3).
      If that's clean too, what's left can't be seen from a running core, and the choice is between
      heavier instruments (the AP doing B2's own power-downs with read-backs; an observer on a P core
      with the E complex down), asking the people who have done this on other chips (Corey's OK to
      post), and writing up what's known.
      **Earlier, the order after the probe (2026-11-10; judgment):** the
      probe ran once (RESEARCH.md, "The probe's run"). Bit 1 of all three coprocessor words read set in
      the state the recipe leaves, the PMP's only after its idle pair: B2's ops 51, 151 and 159 would
      pass, ANS2 comes up when raised, and the bit looks like "this coprocessor is idle". The Mac
      didn't resume with SIO's firmware and the PMP's stopped, so the log is lost; the bytes are whole.
      What's left before op 224, by what can wait for ever: the gate, 0x2922c0040, A2's three steps
      inside the first handshake, eleven clock-generator status words (bit 31 clear after B2's write
      beside each), 0x2922c003c and 0x2922c0038; and the 255-try polls for bit 11 on the power words
      and bit 30 on six gate-status words.
      Next, **built and run: a look that only reads** (`pkexec e1-hook/probe --look` in a safe
      boot; `e1_hook probe=1 look=1`; `e1-hook/look.h` has the list). The probe's guards (no replay,
      every suspend failed), none of its stops, and no register written: it reads 98 words, awake at
      the load and again after noirq: every word those waits read or the engine's wake sequence leaves
      in a known state (fifteen clock-generator blocks' two words each, the six gate-status words, the
      AON words 0x2922c0008, 0x24, 0x38, 0x3c, 0x40, 0x44, HS_B and PHASE, DCS's, the fabric's and
      0x28e20c400, and the 51 power words B2 switches off or polls), logs them in full and fails the
      suspend. Its only writes are its stage, 0x0f, and the group it's reading, to the PMU's scratch,
      so that a read that faults says where. Nothing is stopped and `pmp_sleep_release` isn't loaded,
      so it should be an ordinary failed suspend with the log coming back; that isn't tried, so the
      launcher saves the load's look before it asks for the suspend. Afterwards: a normal restart,
      `m1-crumbs --clear`, `sleep-drain-safe collect`, and the words read against the wake sequence's
      (`~/.local/share/sleep-drain/look/compare.py` and the local decode; the listing stays out of the
      repo). What it gives: what Linux's own suspend leaves in each word after noirq, which is what the
      engine finds only for a word nothing in the recipe after that changes (the DCPs' shutdown, the
      stopped firmware, the SMC's notice, the PMP's requests, the parked cores, macOS's table). Read
      against what the wake sequence B1 leaves (the state B2 is written to start from), each word that
      differs is a lead, and the next one-way run changes the likeliest and reads the marker. What it
      can't give: what the engine's own writes then do.
      After it, still open either way: the gate, which no read from a running core can see open; A2's
      three steps tried from the AP; and the observer on a P core with the E complex down, which would
      say whether the gate follows every core or CPU0's complex.
      **Earlier, the order after run 17 (2026-11-10; judgment):** run 17 put
      the fabric back at 3 and set WD1 as a marker; the marker stood and the restart came at 90.0-91.5 s
      (RESEARCH.md, "M1 run 17"). So B2 doesn't reach its op 224 with every core down: the stall is at
      its gate, in the first handshake or in its power-down. `fabric_up=1` and `wd1_mark=1` stay in the
      recipe, and from here a change that gets B2 further shows as a restart at 120 s or later.
      Next, **built and run: the probe of the three coprocessor words B2 polls** (RESEARCH.md, "After
      run 17", has what it is, "The probe as built" how, and "The probe's run" what it read): SIO's, ANS's and the PMP's ASC + 0x8000,
      bit 1, which the engine waits for after powering each domain up, and which nothing has read. Not a
      one-way run: `pkexec e1-hook/probe` in a safe boot loads `e1_hook` with `--m1-mark`'s parameters
      and `probe=1` and asks for one suspend, which the module fails with -EIO from `prepare_late`
      (not `pm_test=platform`, as first planned: nothing outside the module has to be set). In it the
      module takes the recipe's own steps on SIO and the PMP (the idle pair, RUN cleared, SIO's parents
      raised: writes the runs already make) and reads the three words around each, into the kernel log
      and, as a fallback if the resume fails, a record in the breadcrumbs under stage 0x0e: the step it
      has reached, at 0x6010, and three bytes at the end. New as reads: the three mailbox words, in
      blocks Linux's own driver has mapped, and ANS2's and `ps_pmp`'s power words. It writes one word no
      run has: ANS2, raised as B2 raises it and written back as found. The PMP's display report
      requests are withdrawn at noirq as in the runs (`sleep-drain-pmp release 0xc 0xd`); that module
      asserts them again at resume, here to a stopped PMP, which times out and is logged. The charger
      may stay in. Afterwards SIO's firmware and the PMP's are stopped,
      so the Mac is restarted; then `m1-crumbs --clear` and `sleep-drain-safe collect` as after a run.
      If the Mac goes dark in the probe instead, `m1-crumbs` after the restart says at which step.
      After it, by its reading, which is a lead and not the stall's location (the probe samples the
      recipe's state before any commit, and B2 polls later, after its own raises): a word that never
      shows bit 1 is the next run's change, that coprocessor left differently (idled but not stopped,
      or not power-cycled), with the marker to say whether B2 then gets further; all three showing it
      makes those polls less likely and excludes nothing. Still candidates either way: the gate (the
      awake test below), A2's three steps tried from the AP, B2's waits for actual f after its own
      raises, the bit-11 polls and the bit-30 gate-status polls.
      **Earlier, the order after run 16 (2026-11-10; judgment):** run 16 wrote
      the three cluster words 0x20, all four read 0, and the reset came at 120 s again (RESEARCH.md, "M1
      run 16"): the leftover flags aren't the stall, or not alone. `cluster_ack=1` stays in the recipe.
      Next, one run (RESEARCH.md, "After run 16", has the evidence). **Built and run: run 17, above.**
      It was `pkexec e1-hook/run-floor --quick --m1-mark` in a safe boot, on battery, with nothing attached
      (`fabric_up=1 wd1_mark=1` on run 16's parameters; `--m1-fabric-up` is the same without the
      marker). Corey OK'd four writes on 2026-11-10: the fabric's, below, which stands, and three to
      WD1 at the module's load, which can't work (the kernel's `apple_wdt` owns WD1 awake and stops it
      at suspend: Pullfrog on #72). Shown the marker as it has to be, Corey answered with the standing
      go-ahead to build new steps without waiting, and it's built that way:
      - **WD1 as a marker:** set in the replay's step 4, where the kernel has already stopped WD1, a
        moment before the commit: 0x2922b0014 (bite) := 150 s (0xd693a400), 0x2922b0010 (count) := 60 s
        (0x55d4a800), 0x2922b001c (control) := 4. Nothing is armed awake. Just before the commit CPU0
        reads the three back and records whether the marker stands; if it doesn't, the restart's time
        says nothing about B2. B2 zeroes WD1's count at op 224 of 246, so the restart reads: about
        90 s after the commit, B2 never got there; about 120 s (WD2), it did, and the pair stopped in
        its last ops; about 150 s or dark, the entry completed. Each is the reading that fits with
        nothing else assumed, not a proof of which watchdog fired: 90 s is also a pair that finished
        and a later A sequence starting about 60 s in (run 15's delayed re-arm), and 120 s is also a
        WD1 that can't reset the SoC there. A second run with another count, or with WD1's bite below
        WD2's, separates them, if the first one's time calls for it.
      - **The fabric back at 3 before the table's DCS entries:** 0x28e20c000, low nibble := 3, its awake
        value, which this kernel's `suspend_noirq` lowers to 1 where macOS has 3 (inferred) and A2 then
        asks for 2; up to 10 ms for it to settle; the word read before the write, after it, and at the
        end of step 5.
      - The record takes no new PMU byte. From step 8's command on the run has stages of its own
        (0xd2, then 0xd3 or 0xd1), under which 0x6007 holds one bit for "not all seven held" in place
        of the seven, and with the room that leaves: what the fabric's word read before the write,
        whether it read 0x333 after it and at step 5's end, and whether WD1 stood as the marker.
        `m1-crumbs` reads the restart's time against the marker, and says what else 90 s and 120 s fit.
        It reads it only as far as the record bears it out (Pullfrog on #74): at the run's last
        stage, with no exception pending on CPU0; 120 s only if the sample shows WD2 armed and
        counting with the moved bite and `PHASE` at A2's 4 or 5; 150 s or later only if the sample
        shows WD2 armed and counting, so that its silence means something;
        and the byte itself only if the steps' outcomes landed after its command and its "not all
        held" bit is clear, since step 7 leaves 0xff in the same place. A pair that finishes restarts
        150 s after B2's zeroing, so later than 150 s after the commit by however long B2 took.
      - Two things the marker changes about a run that goes wrong. A hang anywhere from step 4 to the
        commit used to be dark until the power key; it now ends in WD1's restart about 90 s later,
        and the stage says it wasn't the commit's. And step 5's last read of the fabric's word is
        the first access to that PMGR page after the clocks are parked: if it faulted, the Mac would
        restart about 10 s after going dark, at stage 0xa8.
      After it, by its reading: 90 s, the gate itself (which party holds 0x2922c0044's bit 2: an awake
      test that stops one coprocessor at a time and reads the word, each stop needing an OK); 120 s,
      B2's last ops (the PMU command over SPMI first); 150 s or dark, the wake.
      **Earlier, the order after the sweep of 2026-11-10 (judgment):** bit 5
      of a soc-cluster word is an "up done" flag that's cleared by writing 1 (DJ's T8140 driver, and A1
      in this SRAM: RESEARCH.md, "Related work, swept 2026-11-10"). Under Linux ANE0's, AFR's and
      AVEMSR's words still carry it awake, and the table's literal 0 would leave it there, where macOS
      has 0 (inferred: no run has read those words after the 0).
      Next, with Corey's OK of 2026-11-10 for these three words and this value: write 0x20, not 0, to
      0x28e09800c (ANE0), 0x28e098014 (AFR) and 0x28e098020 (AVEMSR), in their places in the table;
      those three waits and DISPLAY's ask for a word that reads 0, not just bit 4 clear; everything
      else as run 15, WD2's bite at 120 s included, so that the ending reads as it did there.
      **Built and run: run 16, above.** It was `pkexec e1-hook/run-floor --quick --m1-cluster-ack` in a safe boot, on
      battery, with nothing attached (`cluster_ack=1` on run 15's parameters; it runs `wd2-bite`
      first, as run 15 did). The 0x20 goes out whatever the word reads just before, as the table's own
      0x20 to PACC0, PACC1 and DISPLAY does; the load log has the nine words awake. A word that never
      reads 0 costs its 10 ms, so the commit can come up to 40 ms later than in run 15. Reading it:
      - The record, in `m1-crumbs`: for each of the four words, whether its flag (bit 5) was still set
        10 ms after its write (0x6006's bits 2-5); and one bit for the four together, whether anything
        else was left in a word that didn't read 0: bit 4 (busy), the target or another bit, such as
        the bit 6 the CPU complexes' down sequences wait for (0x6014's bit 5; its bit 4 marks the
        run). Which word and which bit that was isn't recorded. The run goes on either way.
      - All four read 0, and the reset comes at about 120 s as in run 15, at stage 0xd7: the flags
        weren't what stalls the entry, or not alone. That's a clean negative for this lead.
      - All four read 0, and the Mac stays dark past 3 minutes, at stage 0xd7 with WD2 armed at
        120 s: a candidate for a completed entry, and the steps for a dark Mac in `run-floor`'s
        header apply (the alarm at 60 minutes).
      - A flag stayed in one of the three words the run wrote: the 0x20 didn't clear it there, and
        the ending says nothing about the lead. Next would be A1's own form: 0x2f while the cluster
        is up, then the 0 (two new values, needing Corey's OK).
      - Only DISPLAY's flag stayed: the three took their ack, so the ending still bears on them;
        DISPLAY's, after the table's own 0x20, would be a second lead of the same kind.
      - No flag stayed, but a word didn't read 0: the acks took, and the ending bears on the lead.
        What was left in the word is new; a run that records the word itself would be next.
      - Stage 0xd6 (CPU0 had an exception pending), or an earlier stage: read the ending as that
        stage says, whatever the words read.
      Judgment: the likeliest single difference found so far, perhaps 1 in 3 to change the ending.
      After it, in this order: A2's three settle steps tried from the AP before the commit; the
      fabric's p-state at the commit; the WD1 marker run.
      **Earlier, the order after run 15 (2026-11-10; judgment):** the reset
      followed WD2's bite to 120 s (RESEARCH.md, "M1 run 15"): the entry is stuck, not slow, and it isn't
      a completed entry with a stalled wake (but for a later sequence starting 90.0-91.3 s in, which
      another bite would rule out). The store from user space took, so runs 13 and 14 stand: the SRAM
      can't be written from Linux. What isn't known is how far B2 gets with every core down, and what
      holds its first poll. Proposed, in this order, each needing Corey's OK (the first two have it, of
      2026-11-10, and are done: RESEARCH.md, "M1 run 15" and "The rest of the SRAM, read"; the third
      isn't asked for yet). After those two, 2026-11-10 (judgment): the SRAM's rest holds the clusters'
      and DCS's sequences, and the decode isn't finished (nine shared sequences in another op form, four
      small ones: the notes are with the dump, off the repository). Next at the desk: finish it, then go
      through A2 and B2 again against it for the waits the AP can check or make itself before the
      commit, where a breadcrumb can say how each went: A2's three settle steps first (DCS := 2, fabric
      := 2, 0x28e20c400 := 0). That would be new PMGR writes, each needing Corey's OK, and isn't
      proposed to Corey in detail yet. The WD1 marker run below stays as it is.
      - **A read of the PMU's register 0x0201**, through the nvmem interface `m1-crumbs` reads the
        breadcrumbs with, read-only, in a regular boot: once now, and in the first boot after each run
        from here on. B2's second-to-last step writes 1 there, B0 does at the wake's start, and B1, the
        last of the wake, writes 0. A 1 after a run would say B2 reached its end. A 0 says little until
        it's known whether a restart clears it, and nothing here can show that.
        Read once on 2026-11-10 (Corey's OK of that day), after run 15's reset: 0x02, neither value
        (RESEARCH.md, "M1 run 15"), and 0x02 again in the next boot, with no run before it: 2 is what
        a boot shows. `m1-crumbs` could print it after each run from here on (not built): only a 1
        would be news.
      - **The rest of the SRAM, read-only, in a safe boot.** 37 of the 45 sequences the SRAM's pointer
        blocks name are past the 64 KiB that's been read, at 0x102e0-0x33160: the eight other
        descriptor blocks', the soc clusters' by the look of them (RESEARCH.md, "Before the feasibility
        run"). What they poll is the best lead on B2's first poll that needs no write. `recfg-peek
        --rest` stops at table A's last sequence + 0x10000, so it needs a stage that reads on to the
        SRAM's end, 0x70000, the same way: 16 KiB pieces, each saved. Then the decode, at the desk.
        Built in #68 as `recfg-peek --to-end`, and run 2026-11-10: all 24 pieces read, no fault
        (RESEARCH.md, "The rest of the SRAM, read"). `recfg_peek`'s stage 8, a piece by its
        index, 24 times, each in a directory of its own, saved after every fourth piece and at any
        stop, with `kernel.panic` set to 10 first. A piece that reads all ones stops the pass, as a
        result. A read whose fault panics the kernel restarts the Mac 10 s later with the pieces up to
        the last save kept; a reader that's only killed ends the pass, saved. What `collect` brings in
        reads differently in the two cases. After a panic the saves end at a group's boundary (r03,
        r07, ...): the read that faulted is one of the four pieces after it, and the others of those
        four were lost with it, read or not (the screen's last "reading" line may be a piece early
        too). After a reader that was killed, the last directory saved is the piece it died in, with
        the failure in its log and a dump that may be short. The run: in a safe boot, `pkexec
        e1-hook/recfg-peek --to-end`; before it, in the merged checkout, `cc -O2 -Wall -o
        e1-hook/recfg_peek e1-hook/recfg_peek.c`; after it a normal restart and `collect`. The dumps
        go beside the first one, off the repository.
      - **A marker run that needs no SRAM write: WD1.** Past its power-downs, B2 zeroes WD0's and WD1's
        counts. CPU0 would arm WD1 before it goes down, with a bite of 60 s and its count set 20 s short
        of it, and WD2 at 120 s behind it as in run 15. A reset 20 s after the commit: B2 didn't reach
        that step within 20 s. A reset at 60-80 s: it did, at T - 60 s, and the stall is in B2's last
        twenty ops or in A2's tail. Three new writes, to registers Linux's `apple_wdt` owns (WD1's
        count, bite and control). Whether WD1's count takes a value other than 0 is to be read back
        awake first. Judgment: a reset at 20 s, about 6 in 7.
      Then back to guessing: the internal PCIe ports (maralcbr's `lab_pcie_ports_down`, about 13 writes
      per port), each with Corey's OK.
      **Earlier, the order after run 14 (2026-11-10; judgment):** the SRAM
      dropped the 64-bit store too (RESEARCH.md, "M1 run 14"), so the sequences can't be edited from
      user space and the markers are off. Next: move the reset's time
      without the SRAM, by writing WD2's bite register itself. One register, 0x2922b0024, and one value,
      0xaba95000 (2,880,000,000 ticks, 120 s; a 32-bit bite ends at about 179 s), at two moments
      (Corey's OK of 2026-11-10 for exactly that; built in #66 as `run-floor --m1-wd2-bite`; ran
      2026-11-10 as M1 run 15: both stores took, and the reset came at 120 s):
      - **The control, awake.** In the run's safe boot, before anything is loaded, one store to that
        register made as `recfg_poke` makes its own, from user space through `/dev/mem`, and read back
        (WD2 isn't armed awake, and its bite reads 90 s). If it takes, a store of that kind works on this
        Mac and the SRAM's refusal is the SRAM's. If it doesn't, runs 13 and 14 say nothing about the SRAM,
        and the same SRAM word stored from the kernel becomes the next test (its own OK).
        As built: `e1-hook/wd2-bite`, which run-floor runs first: `wd2_poke check` (WD2's control, count and
        bite, read-only), saved, then `wd2_poke patch`, saved. It stores only if the control reads 0 and
        the bite 90 s, and reads the three words back. The run goes on whether the store took (exit 0) or
        didn't (exit 5), each only with its record saved, and stops, with nothing loaded, if WD2 isn't as
        it is awake (exit 3), if the three words read some other way after the store, or if a save fails
        (it can leave the boot partition mounted: restart). It makes one store in a boot: run again in
        that boot, it checks, saves, and gives the first one's result. A bite that reads 120 s before any
        store in a boot (exit 7) isn't a store that took: nothing is written, there's no control, and the
        run goes on; it would say the 120 s survived a restart. Nothing writes the 90 s back: the OK is
        one value, WD2 isn't armed awake, and a restart undoes it (inferred).
      - **The run.** Run 12's recipe, with CPU0, once it has let the others go after the commit and has
        seen RESET_EN (so A2's opening has written its 30 s), writing the bite once, reading it back,
        reading that RESET_EN is still set and the count still moves, recording those, and going down.
        The sample's path is `recfg_bite=1`'s, which never ran on the Mac, with the write and three reads more.
        As built: `e1_hook wd2_bite=1` (on `ps_words=1`, never with `recfg_bite=1`). The load refuses if WD2
        reads armed, or its bite 30 s. After the commit and the alarm there's no stage 0x4f: CPU0 lets the
        others go, waits for RESET_EN (up to 0.3 s), reads the bite, writes it only if RESET_EN showed,
        reads the bite and the control again and the count twice (up to 1 ms), then `PHASE`, and sends stage
        0x57 (0xd7; 0x56 if it had an exception pending) with one byte at 0x6005: bits 1:0 the bite before
        the write (1 A2's 30 s, 2 120 s, 3 its awake value), 2 RESET_EN seen and the write made, 3 the bite
        120 s after it, 4 RESET_EN after it, 5 the count changing, 7:6 `PHASE` (0, 4, 5, another). WD2's
        count and control are never written.
      WD2 has been on e1_hook's never-written list until now. The write leaves it armed and changes only
      its timeout, so a stuck entry should still end in a reset, at 120 s; that a moved WD2 still bites
      is what a reset at the moved time would show, and isn't known before it. The dark-for-good rule
      moves from 2 minutes to 3.
      How the ending would read (RESEARCH.md, "M1 run 14", has why). One run narrows the cases, and none
      of these is a verdict by itself:
      - a reset about 120 s after the commit: fits A2 arming last and never closing, stuck and not slow.
        A2 closing and a later A sequence starting at about 90 s would look the same (far less likely,
        judgment), so a second run with another bite decides: the reset follows the bite or it doesn't;
      - dark past 3 minutes: a candidate for a completed entry, and inconclusive alone, since the write
        may itself have kept WD2 from biting. Read with CPU0's record (RESET_EN still set, the count
        still moving after the write) and the battery's drain over the dark stretch, and to be repeated
        before it's called one (the alarm is an hour out: the power key);
      - a reset at about 30 s with the bite read back as 120 s: a later A sequence re-armed WD2 within
        a second or two, a completed entry and a stalled wake; or WD2's bite isn't compared live (WD1's
        is, by `apple_wdt`'s own use of it);
      - a reset at another time T: a later sequence started T - 30 s after the commit.
      The byte says how far to trust each (m1-crumbs prints it): the write counts as made only if the
      bite read 120 s after it with RESET_EN still set and the count still changing; A2 is named only
      while `PHASE` reads 4 or 5, since every A sequence opens with the same 30 s; stage 0x56 means CPU0
      likely stayed up, and then no ending is a completed entry. A reset at about 120 s with no stage
      0x56 or 0x57 on record: the write was made (it doesn't wait on raw SPMI) and its record didn't land.
      Judgment: stuck, about 3 in 4. The longer dark stretch may also give the coulomb counter enough to
      tell a SoC that's still powered from one that isn't (not checked). Then back to guessing: the
      internal PCIe ports (maralcbr's `lab_pcie_ports_down`, about 13 writes per port), each with Corey's
      OK.
      The run: `pkexec e1-hook/run-floor --quick --m1-wd2-bite`, in a safe boot. Before it, in the merged
      checkout: `make -C e1-hook` (run-floor refuses an `e1_hook.ko` older than `wd2_bite.h` too) and `cc
      -O2 -Wall -o e1-hook/wd2_poke e1-hook/wd2_poke.c`. Corey times the dark stretch. After it, in the
      first boot and before anything restarts the Mac: `m1-crumbs`, then `--clear` and `collect`.
      **Earlier, the order after run 13 (2026-11-09; judgment):** the reconfig
      SRAM didn't take the write (RESEARCH.md, "M1 run 13"): a lock set before Linux runs, most likely,
      which Linux can't clear (inferred). Before giving the approach up, one cheap test of the next
      likeliest cause, the store's width: the same change as one aligned 64-bit store
      at 0x292f02010, the bite's new value in its low half and 0x292f02014's own value (4) in its high
      half, awake in a safe boot, with the ten words read before and after (Corey's OK of 2026-11-10 for
      that store; built in #64; ran 2026-11-10 as M1 run 14, and the store was dropped). `recfg_poke`'s put-back and `restore`, which the OK's one
      write doesn't cover and which don't run by themselves, are the same store with the old bite. It
      runs as run 13 did, `pkexec e1-hook/run-floor --quick --m1-recfg-bite` in a safe boot (this recipe
      has no position read, so no awake pass comes first). If the store takes, the feasibility
      run goes ahead in that boot, and the reading guide under "the order after run 12" is its guide; if
      it stops at the write again (exit 5, "THE WRITE DIDN'T TAKE"), a lock is near certain and the
      markers are off. A store that lands as anything else in either half is answered with one more
      store, both words as they were found, and ends the run at exit 5 too; one that faults restarts the
      Mac about 10 s later. Before the run: `cc -O2 -Wall -o e1-hook/recfg_poke e1-hook/recfg_poke.c` in
      the merged checkout (recfg-bite refuses a writer older than its source); the module and
      `recfg_peek` are unchanged since 7dc57fd and stand. Then back to
      guessing: the internal PCIe ports (maralcbr's `lab_pcie_ports_down`, about 13 writes per port), each
      with Corey's OK.
      **Earlier, the order after run 12 (2026-11-09; judgment):** the power
      words changed nothing (RESEARCH.md, "M1 run 12"). Next: stop guessing rungs and instrument the engine
      through its reconfig SRAM (RESEARCH.md, "A different approach"). First A2's WD2 bite changed to 45 s
      (Corey's OK of 2026-11-09 for that one word), with CPU0 reading WD2's bite and `PHASE` after the
      commit, once it has let the other cores go: the new bite says the engine ran the changed word, and only the old bite with `PHASE` at 4 or 5,
      A2 before its last phase, and RESET_EN seen, says it didn't. The reset time is read with that and never decides it: an unchanged reset near
      30 s is inconclusive, and 45 s doesn't by itself say A2 is the sequence that stalled, since a later A
      sequence re-arms WD2 with its own 30 s (RESEARCH.md has the cases; a second bite value settles the
      45 s one). Then bite markers to read how far the engine gets, each needing Corey's OK. A study for the
      first of them is done at the desk (kept off the repo, "State that lives on the MacBook"): ten words of
      A2 right behind its first handshake wait, turning the three ops there into a second, full WD2 arming
      with a 60 s bite, the opening left at 45 s. A reset at 45 s would then say A2 never got past that
      wait with every core down; 60 s + t that it passed at t. Not proposed to Corey yet. The PCIe ports
      stay the next guess only if the write doesn't take, or the old bite is read with `PHASE` at 4 or 5.
      Rebuild e1_hook for aurora15 first.
      Ran 2026-11-09 as M1 run 13, and stopped at the write: the SRAM didn't take it (RESEARCH.md, "M1 run
      13"). `pkexec e1-hook/run-floor --quick --m1-recfg-bite` (`e1_hook recfg_bite=1`, on run 12's
      recipe). In order:
      - Before anything is loaded, `e1-hook/recfg-bite` reads the ten words that say where the bite is
        (`recfg_peek`'s stage 6), saves that, makes the one write (`recfg_poke patch`: 0x292f02010, from
        0x2aea5400 to 0x405f7e00), reads all ten again and saves. A word that can't be changed ends the run
        there, as its result: exit 3 if the ten words aren't as expected, 4 for another stop before the
        write, 5 if the ten don't read as meant after it, a restart about 10 s later if it faults.
      - Nothing puts the old value back by itself: the OK is one write. After it the word reads 45 s until
        something changes it, and every way out says so. `recfg-bite --restore`, by hand in a safe boot,
        writes 30 s again (only over patch's own value).
      - The module never writes the SRAM. Its load refuses unless table A's entry 2 and A2's opening read
        as expected with the new bite, and unless WD2 is in its awake state. Step 8 reads the word once more.
        After the commit and the alarm there's no stage 0x4f: CPU0 lets the others go, waits for WD2's
        RESET_EN (up to 0.3 s), reads WD2's bite, then `PHASE` (up to 10 ms while it reads 0), and sends
        stage 0x47 (0xc7; 0x46 if it had an exception pending) with one byte at 0x6005: bits 1:0 the bite
        (1 new, 2 old, 3 its awake value), 5:2 `PHASE`, 6 RESET_EN seen, 7 the SRAM word still new in step 8.
      - After the run, in the first regular boot: `m1-crumbs`, then `--clear` and `collect`, then `pkexec
        e1-hook/recfg-bite --after`, the read that says whether a restart brings 30 s back (it goes only if
        the collected record says the word read 45 s when the Mac went down, with nothing left to collect;
        its own record is on the disk before the read, so a read that hangs the Mac still counts as the
        one read, and a reader that stops before reading doesn't). If it reads 45 s still: no
        other one-way recipe and no macOS before `recfg-bite --restore` in the next safe boot, Corey's call.
      - No restart and no system update before `m1-crumbs` has run: the reset time is right only in that
        boot, and run 12 lost its own that way.
      - Before the run, for aurora15: `pkexec bash install.sh` (pmp_sleep_release and smc_peek are built
        per kernel; run-floor now refuses a stale pmp_sleep_release before it loads anything), `make -C
        e1-hook`, and `cc -O2 -Wall -o e1-hook/recfg_peek e1-hook/recfg_peek.c`, the same for `recfg_poke`.
        run-floor refuses an `e1_hook.ko` older than `e1_hook.c`, `recfg_bite.h` or `m1_position.h`: the
        byte's layout changed between this build's two versions under the same stage, and the older
        module's byte would read the other way round.
        The safe boot's image is rebuilt by `sleep-drain-safe boot` itself; never pick its GRUB entry by hand.

      How its ending reads, beyond RESEARCH.md's cases (m1-crumbs prints the reading for the byte):
      - The launcher stops at recfg-bite, exit 5, "THE WRITE DIDN'T TAKE": the SRAM is locked against a
        write from here (PongoOS stops at a set lock for the same reason). Not a run.
      - The Mac restarts about 10 s after the command, before the reading's minute: the write faulted. The
        check's record and its "next:" line are on the boot partition; there's no write record.
      - Stage 0xce with 0x6016 = 0x00, and a restart 10-13 s after going dark (or dark for good): a fault,
        or a hang, before the commit, and the step-8 read of the SRAM is the new suspect.
      - Stage 0xce with 0x6016 = 0xbd: the commit and the alarm happened and the sample's command didn't
        land. No sample; a reset at 45 s then suggests the edit ran without showing it.
      - The new bite without RESET_EN while `PHASE` reads 0, 4 or 5, or the awake bite, and a Mac that
        stays dark: WD2 was never armed (the value word after the bite, or the edit itself). Not a
        completed entry: the power key.
      - The new bite without RESET_EN and any other `PHASE`, 7 above all: how a finished A2 looks, since
        every A sequence clears RESET_EN at its end. A Mac that then stays dark may be a completed entry.
      - Stage 0xc6: CPU0 had something pending after its reads, so it likely never went down; the bite's
        reading stands, the reset time says less.
      - The old bite with `PHASE` 4 or 5 and RESET_EN seen says the engine didn't take the bite from this
        word; without RESET_EN it decides nothing, since that isn't the state A2's opening leaves. Before
        dropping the approach: the rest of the SRAM (only 64 KiB of 0x70000 are read) could hold a copy.
      **Earlier, the order after run 11 (2026-11-09; judgment):** SIO's
      firmware stopped and CPU0 sent straight down changed nothing (RESEARCH.md, "M1 run 11"). Next, needing
      Corey's OK: the remaining 20 power words at macOS's state, in one run (the list and values are in that
      section), about 1 in 6 as a blocker. Done as one group because a run costs the same for 3 words as for
      20, and a changed ending can be split afterwards. Then the internal PCIe ports (maralcbr's
      `lab_pcie_ports_down`, about 13 writes per port), each with Corey's OK.
      Ran 2026-11-09 as M1 run 12: `pkexec e1-hook/run-floor --quick --m1-power-words` (`e1_hook ps_words=1`, on run 11's
      recipe), Corey's OK of 2026-11-09 for exactly those 20 words and values. At the end of step 5, after
      the table (its apcie[2] words reach the PCIe side) and before the stop bits, children first and the
      fabric last. Sixteen go to target 0, up to 10 ms each for actual 0; the four fabric and PCIe words
      keep target f with macOS's auto floor and are read back. 0x6013 = 0xc0 | one bit per group (bit 0 the
      UARTs, 1 MSG, 2 USB_AON, 3 ATC PCIE, 4 COMMON, 5 the fabric words), in place of 0xa5. How to read it:
      the same reset at 30-32 s with the groups as asked says the power words weren't enough; a last stage of
      0xa8 is a hang in the words or lost SPMI; a reset well away from 30 s or dark past 2 minutes is new.
      **Earlier, the order after run 10 (2026-11-09; judgment):** the commit
      written once and the SMC told changed nothing (RESEARCH.md, "M1 run 10"), and the comparison with
      the working drivers ("The working drivers against this recipe") corrects the line below: macOS's
      waits are used up, its power states aren't. Next: SIO's firmware stopped (needs Corey's OK:
      the idle pair and a RUN write at 0x39bc00044), with CPU0 taken straight to its deep WFI (no new
      address; the sample goes, and K3b's and K5's outcomes need another place in the bytes). Then the
      internal PCIe ports and the remaining power words, one group at a time, each with Corey's OK.
      Ran 2026-11-09 as M1 run 11: `pkexec e1-hook/run-floor --quick --m1-sio-stop` (`e1_hook sio_stop=1`,
      with `hold_nowatch=1` in place of `position=1`, on run 10's recipe), Corey's OK of 2026-11-09:
      SIO's RTKit idle pair once at the first `prepare`, after the DCPs and while SIO has power, and if
      that returned 0, one read-modify-write clearing RUN at 0x39bc00044, read back. CPU0 goes straight
      to its deep WFI after the commit, so there's no sample. 0x6012 has the steps' outcomes, written
      after stage 0x4e with 0x6013 = 0xa5 in one command, so a lost record reads as lost and not as
      timeouts: bits 4:0 K3b's, bit 5 the SMC's ack, bits 7:6 SIO's (0 its idle pair timed out, 1 failed
      another way, 2 returned 0 but RUN didn't read 1 then 0, 3 stopped). Stages 0x4e and
      0x4f in place of 0x5a and 0x5b, with K4's bit 7 (0xce, 0xcf). How to read it: SIO's code 3 with the
      same reset at 30-32 s says SIO and CPU0's second weren't enough; a reset well away from 30 s or
      dark past 2 minutes is new.
      **Earlier, the order after run 9 (2026-11-09; judgment):** every
      macOS wait is now met (`qto` 0x00), the PMP and both DCPs are stopped and SIO's subtree is
      up, and the reset and B2's gate words at about 1 s are unchanged, so the known differences at
      the PMGR level are used up. Next: a side-by-side of this recipe against the two Linux
      entries that complete and can be read, DJ's T8140 and niteria's T8132 (RESEARCH.md,
      "Related work"), for what they do that this doesn't. Cheap runs beside it: ran 2026-11-09 as M1 run 10, `pkexec
      e1-hook/run-floor --quick --m1-macos-end` (`e1_hook one_commit=1 smc_idle=1`, on run 9's recipe):
      the commit written once (macOS's T6000 table has one, no new register), and after K4
      SetAPPower 0x201 alone to the SMC, 6 ms after the rest and followed by 30 ms, which every
      completing recipe sends (a new RTKit message: Corey's OK of 2026-11-09). 0x6005 bit 0
      says the SMC acked; `qto` and the sample read as in run 9. T8103 completes with and without
      the notice and T6020 sent it and still reset, so low odds alone. A reset 30-32 s after
      the commit is the same ending.
      **Earlier, after run 7:** SIO's subtree and the PMP were out of the way, and DISPLAY the one
      macOS wait left unmet, so the display chain (rung 6) came next.

      **Done 2026-11-09 (M1 runs 8 and 9, RESEARCH.md): the display rung, `pkexec
      e1-hook/run-floor --quick --m1-disp-off`** (`e1_hook disp_off=1`, on `--m1-sio-pmp`'s
      recipe). Run 8 tried it with K4's idle pair, and neither DCP stopped. Run 9, as below: both
      stopped, their domains off, `qto` 0x00, the sample as run 6's, and the reset at 29.7-31.4 s.
      What follows is the plan as it ran. Corey's OKs of 2026-11-09, the second after run 8:
      - At the first suspend's `prepare`, before noirq and `slpa` (where macOS stops them and
        DeepIdle's patch did): both DCPs Linux keeps running through s2idle, the internal one
        (dcp@38bc00000) and the external one (dcp@289c00000): `apple_rtkit_shutdown`
        (SetAPPower 0x10, then SetIOPPower 0x01), as Linux's NVMe suspend and DeepIdle's
        `test_sleep_off` do, then, if that returned 0, one read-modify-write clearing RUN
        (0x38bc00044, 0x289c00044), read back, with no idle gate.
      - Step K3b, right after `slpa` and before K4. Only for a DCP that stopped: its two
        domains to target 0, child first (T600x's tree has no third, system, domain), as the
        power-state driver asks for it, each polled up to 10 ms (disp0_cpu0 0x28e580350,
        disp0_fe 0x28e580328, dispext0_cpu0 0x28e080280, dispext0_fe 0x28e080258; the last
        two on ps_pmp's page, never its word).
      - Bytes: sample 1's byte B holds K3b's outcome in its low five bits (each DCP's two-bit
        outcome: its shutdown timed out, failed another way, returned 0 but RUN didn't read 1
        then 0, or stopped; and whether every domain turned off read off) under the
        gate's three, no SIO class, RESET_EN or count, so the position stages are 0xc8,
        0xc9, 0xca, 0xcc and 0xcd (bit 3 up). `m1-crumbs` decodes them, and `--clear` disarms
        the alarm at each. Stage 0x84 is K3b done, before K4's 0x83.
      - `--quick` (`run-floor`, any recipe): a 1-minute reading, and no 20 minutes off the
        charger. For a run whose question is how it ends. A run that goes dark for good is
        repeated without it before any drain number from it counts.
      - How to read it, in this order:
        - Stage below 0x80 in a position run, or 0x02: K3b stalled before its breadcrumb;
          the power key.
        - `qto` (0x6006) bit 4: clear for the first time on any chip means DISPLAY's
          power-down settled with the chain off.
        - The display bits: anything other than 0x1f means a DCP or a domain didn't
          stop, and `m1-crumbs` says which and how; that DCP's load-log line has the baseline.
        - The gate bits against run 7's: `PHASE` past 4, `HS_A` bit 24 up, or 0x2922c0040 bit
          1 clear means the gate opened with CPU0 up, so the display was what held it.
        - The ending: a reset 30-32 s after the commit is the same ending, and then the
          known differences from macOS are used up: back to the desk rather than another
          rung. A reset well away from 30 s, or dark past 2 minutes, is new. An early
          wake or restart could be a memory-controller error display power-off raises
          (RESEARCH.md, "Related work"), not engine progress.
        - If a DCP's byte says its shutdown timed out or failed: the firmware wants a
          preamble first. Next, with Corey's OK: setDCPPower(0) (`dcp_sleep()`, Hector
          Martin's order) or A500 with its callbacks answered (DJ's and niteria's).
      **Earlier, the order after the position read (2026-11-09; judgment):** the read stopped at the row no rung addresses, with CPU0
      up, and neither a sample from a core still up nor the next boot can show where
      the engine stops with every core down. About 2 in 3 that CPU0 being up is what
      holds B2's gate (T8140's and T8103's statements; 0x2922c0044 bit 2 reads clear
      awake with every core running, so the awake pass doesn't exclude it): the gate
      then opens once the last core is down, as in runs 1-5, and the stop is further
      on, with B2's op 50 still the leading candidate. About 1 in 3 that the gate is
      closed in every run for another reason, with DISPLAY and the PMP the known
      candidates. Each blocker hides the next and nothing senses past the first, so
      the recommended next run is cumulative (Corey's pick): SIO to macOS's state
      (rung 5, a new PMGR write, Corey's OK first) and the PMP out (rung 3, OK'd) in
      one run, keeping one position sample at about 1 s, so that CPU0 goes down with
      the engine still having about 29 s, which also detects the 1-in-3 branch. A
      different ending: subtract one at a time. The same reset: the display chain
      (rung 6) goes on top. `--m1-hold-nowatch` stays behind these.

      **Done 2026-11-09 (M1 run 7, RESEARCH.md): the combined rung, `pkexec
      e1-hook/run-floor --m1-sio-pmp`** (`e1_hook sio_on=1`, on `--m1-pmp`'s recipe with
      `position=1`): stage 0xc5, SIO_CPU's wait met for the first time (`qto` 0x10), the PMP's
      CPU stopped (0x6015 = 0x8e), the sample as run 6's but for SIO_CPU's class, and the reset
      30.0-31.5 s after the commit. What follows is the plan as it ran.
      Corey's OK and picks of 2026-11-09, "let's be ambitious":
      - Three new PMGR writes, in step 5 just before entry 61, each with genpd's own
        resume word (`safe-journal-20261106T201952.txt` L6172-L6260): `ps_sio`
        (0x28e580180) := 0x0f00000f, UART_P (0x28e580230) := 0xf, SPI_P
        (0x28e5801e8) := 0xf, each polled up to 10 ms for actual f, and the run goes on
        either way. B1 raises the three before SIO_CPU, and B2's op 50 waits for
        SIO_CPU's actual f. A raise that stalls is dark at stage 0x90 (the power key).
      - The launcher withdraws the PMP's display report requests first
        (`sleep-drain-pmp release 0xc 0xd`, the module used on earlier nights; a
        reboot undoes it), as T8140's driver does before it idles the PMP.
      - The PMP's K4, as OK'd on 2026-11-08 (rung 3).
      - One position sample at about 1 s, and CPU0 then goes down at once, leaving the
        engine about 29 s. There's no second sample, since 0x6015 stays K4's byte. No
        `recfg-peek --position` pass: run 6 read every one of these addresses after
        the commit, and the load log has them awake.
      - Several variables at once on purpose: each blocker hides the next and nothing
        senses past the first.
      - Bytes: the position stages with bit 7 set from K4 on, 0xc0, 0xc1, 0xc2, 0xc4
        and 0xc5 (no 0xc3). 0x6007's bits 7:1 are the cores that held, and its bit 0
        says all three raises read on (at 0xc0 and up; below that a clear bit can be
        a plain `--m1-pmp` run). 0x6015 is K4's byte, as in rung 3. `m1-crumbs` decodes
        them, and `--clear` disarms the alarm at each.
      - How to read it, in this order:
        - Stage 0x90, dark: one of the raises stalled. The power key, then `m1-crumbs`.
        - 0x6007 bit 0 clear at 0xc0-0xc5: a raise didn't read on within 10 ms, so the
          SIO half of this run wasn't tested.
        - `qto` (0x6006) bit 6: clear for the first time on this Mac means SIO_CPU
          settled at entry 61's wait with its parents up. Still set with 0x6007 bit 0
          set: its parents are up and it still doesn't settle (AUDIO_P, or a state
          nothing names): new.
        - 0x6015: as in rung 3 (0x8d-0x8f: the pair acked, idle seen, RUN read 1
          then 0). Bits 5-4 non-zero: the PMP half wasn't tested.
        - The sample against run 6's bytes (0x14 0xdc): the same means the gate
          didn't open with CPU0 up, which is what about 2 in 3 expects and says nothing
          about the rest. `PHASE` past 4, `HS_A` bit 24 up, or 0x2922c0040 bit 1 clear:
          the gate opened with CPU0 up, the 1-in-3 branch, and the bytes say how far B2 got.
        - The ending: a reset 30-32 s after the commit is the same ending, and the
          next rung goes on top. A reset well away from 30 s, or dark past 2 minutes, is
          new: leave it at least 30 minutes, end it before about 55 (the armed alarm),
          then `m1-crumbs`, `--clear` and the BQCC reading.
      **Earlier, the order after the hold run and the decode of the engine's SRAM
      (2026-11-08; judgment):** first the
      position read (below; read-only, its addresses OK'd on 2026-11-09), then
      whichever rung it points at; `--m1-hold-nowatch` comes after it.
      Expected, not established: SIO to macOS's state (rung 5, Corey told first)
      if the engine sits at SIO_CPU's wait, then the PMP out (rung 3, OK'd
      2026-11-08, `--m1-pmp`) on top of it; the PMP out first if the engine sits
      in the entry's p-state step at DCS or fabric, which the PMP owns on this
      Mac. The display chain (rung 6) moves behind these, not out of the ladder:
      the pair that looks like the entry doesn't poll it, whatever T8140's do,
      but its first poll is an unidentified status word and a wait below the
      sequences isn't excluded; it comes back if the position read stops at
      B2's opening gate. Earlier, **after DJ's T8140 driver:** every
      core held (rung 2), then the PMP out, then the display chain. Earlier still,
      **after run 4:** the PMP out (rung 3) first if Corey OKs its new RTKit
      message and ASC write, else every core held (rung 2), which needs only
      Corey's go; then, beside the ladder, the reconfig SRAM read and DJ's T8140
      driver (both OK'd by Corey, 2026-11-08); then rungs 4-7 as numbered. Corey
      picks.

      **Done 2026-11-09 (M1 run 6, RESEARCH.md): where the engine stops, the position
      read.** The commit starts A2, which sits at its first handshake (`PHASE` 4,
      `HS_A` bit 31 up, bit 24 clear, WD2 armed at the commit), the same at about 1 s
      and about 25 s; B2 is at its first poll (0x2922c0044 bit 2, clear) or hasn't
      started; the reset 30.0-31.9 s after the commit. The words don't survive WD2's
      reset, so the next-boot pass gives nothing. What follows is the plan as it ran.
      RESEARCH.md's SRAM section names the registers that say which
      sequence and which round the engine is in; nothing had read them. Corey
      OK'd the new read-only addresses below on 2026-11-09, with the repeat read
      in the regular boot after the run. It adds
      no new write and no new PMU byte. The B2 op numbers are the decode's
      per-register count (RESEARCH.md). As built: `e1_hook position=1`
      (`run-floor --m1-position`, on `--m1-hold`; `e1-hook/m1_position.h` has the
      bytes), `recfg-peek --position` (the awake pass, which run-floor requires in
      the same boot) and `recfg-peek --position-after` (the next-boot pass).
      - The new addresses: `PHASE` 0x2922c0110, `HS_B` 0x2922c010c and the gate
        words 0x2922c0044 and 0x2922c0040 (page 0x2922c0000, new to the hook),
        `HS_A` 0x2925c4004 (the commit's own page), the state word 0x2922b801c (a
        new word on page 0x2922b8000, which only `observe=1` has mapped so far),
        and 0x28e20c400 (the DCS p-state page, already mapped). WD2's control
        0x2922b002c and count 0x2922b0020 and SIO_CPU 0x28e580188 aren't new: runs
        2 and 3 read them after the commit. Not new, and left out: 0x2922b8028 and
        0x2922b8040 (T8103's progress-register offsets, Naeem's linux-s2r README):
        run 2 read them as 0 awake and their low bytes as 0 after the commit
        (RESEARCH.md, "M1 run 2"), and no T6000 sequence read so far touches them.
        Also left out: the three ASC words B2 polls at +0x8000 (live mailbox blocks,
        nothing documents offset 0): awake, one per boot, once something needs them.
        No run has read DCS or the fabric after the commit, and this one doesn't.
      - Awake first, in the same safe boot, each read saved before the next, as
        `recfg-peek` does (`recfg-peek --position`; WD2's two words and SIO_CPU, which
        runs 2 and 3 read after the commit, go first as one stage, then the seven
        new ones, one a stage, and a last `pdone/done.txt` says every read returned):
        the baseline of every word, and a bad address faults
        there, not after the commit (it doesn't show the words read after the
        commit: the guide says what a lost sample looks like). `run-floor
        --m1-position` refuses without that pass's mark in /run. The load log has the
        sampled words once more, 10 minutes before the commit. Then the same pass
        again in the first boot after the run's reset (`recfg-peek
        --position-after`), after `m1-crumbs` and `sleep-drain-safe collect`: if
        `PHASE`, the `HS` words and the state word survive WD2's reset, that is the
        engine's position at the reset, at no new byte: with the reset near 30 s and
        a last stage of 0x43 or later, after at most about 5 s with every core down
        (CPU0 goes down after sample 2, about 25 s in), and none at stage 0x44, where
        CPU0's own WFI may not have held. Below 0x43 the time isn't known: raw SPMI
        failed (CPU0 goes straight down, by about 1 s) or CPU0 died in its wait, so
        up to nearly all of the 30 s, or none if it hung. They may not survive
        (T8103's progress registers don't survive a WD1
        reset), and a value equal to the awake baseline says nothing. That second
        pass runs in a regular boot, the one read of this kind outside a safe boot:
        the OK covers it, read-only, for addresses the safe-boot pass read without
        a fault. It refuses in a safe boot and unless the newest pass on record
        finished (its collected `done.txt`).
      - The run: `--m1-hold`'s recipe and one change. CPU0, having read the others
        down and sent stage 0x40's bytes, stays up, every exception still masked,
        and samples these words twice, about 1 s and about 25 s after the third
        commit. Two samples, so a stop can be told from slow progress, since the
        unit of B2's early delays isn't known; the second is late because op 50's
        count field, 0xff, may expire, and only the state near the bite is a stop.
        Each sample's bytes go out right after it's taken, before the wait for the
        next (the first SPMI error stops every later crumb, and these are the run's
        only record). Then the last stage (0x45, or 0x44 with something pending),
        the acks, its deep WFI. Reads only. If the
        sequences started at the commit, WD2's reset ends the run at about 30 s;
        that isn't shown with CPU0 up, so a reset later than that, or dark past 2
        minutes, goes by the guide below and run-floor's steps.
      - Bytes (the OK'd range, no new PMU byte): the hold run read 0x6007, 0x6012,
        0x6013 and 0x6015 as 0xfe, 0xfe, 0, 0 (held, took the release, pending
        before the WFI, pending at the stop request), so this rung gives those four
        up: 16 bits per sample, no room for raw words. The layout as built
        (`e1-hook/m1_position.h`). Byte A: `PHASE` bits 3:0, `HS_A` bits 31 and 24, and
        the state word's class (0xa03, 1, 0xa02, other). Byte B: SIO_CPU's word as a
        3-bit class, tested in this order so the classes don't overlap (all ones,
        a failed read; target 0 with bit 11 set; target 0 with bit 11 clear; then,
        with any other target, 27:24 not f; f with actual not f; f with actual f),
        WD2's RESET_EN, WD2's count within 0.25 s of CPU0's own time since the first
        commit write (the preamble ran at the commit, at 24 MHz, with no re-arm
        between samples), and the gate's three bits (0x2922c0044 bits 2 and 3,
        0x2922c0040 bit 1). Sample 1 goes to 0x6012-0x6013 in one command, sample 2
        to 0x6007 and 0x6015. 0x6005 bit 0, unused in hold's stages, says whether
        SIO_CPU's 27:24 read f at entry 61's wait, the reference for its class. `HS_B`
        and 0x28e20c400 don't fit: they stay in the awake passes. Stages (`m1-crumbs`
        decodes them, and `ALARM_STAGES` and `HOLD_AFTER` have them, or `--clear` would
        leave the run's alarm armed): 0x40 in place of 0x5c, the release and the watch
        done (in one command with 0x6005-0x6007; 0x6014's PCPM bits go alone just
        before it); 0x41 sample 1's reads begin; 0x42 its bytes landed; 0x43 sample 2's
        reads begin; 0x45 both landed and nothing pending before CPU0's WFI (0x44:
        something was, which a read that failed after the commit would leave). So
        0x41 and 0x43 mean a stop in a sample's reads or sending, and neither sample's
        bytes are read below the stage after them. If raw SPMI has already failed,
        nothing can be recorded and CPU0 goes straight down. `--m1-pmp`
        keeps 0x6015, so the position bytes and the PMP's byte can't share one run
        unless another moves.
      - How to read it. `PHASE`: 4, 5, 7 is the entry pair's, A2's; 6, 9 pair 3's; 0
        pair 0's; 2, 8, c, d, a, b, 3 pair 1's; only table A writes it, and it keeps
        its last value; another value isn't from the sequences read so far. The B2
        positions below are inferred: that `HS_A` bit 24 follows `HS_B` bit 1 and
        `HS_B` bit 0 follows `HS_A` bit 31 is the decode's reading, and no sequence
        reads `HS_A` bit 31, so that it reads back isn't shown (if a sample's bit 31
        reads low at `PHASE` 4-7, go by `PHASE` and bit 24 alone). The same values in
        both samples mean the engine didn't move between them (a count-bounded poll
        that hasn't run out looks like that, which is why the second sample is
        late), and none of these words changes between B2's ops 53 and 229 either;
        a change means it was still moving at the first, and the second is the
        nearer place. Anything no row lists, or a value the awake pass makes
        implausible (a failed read stays pending, masked, and only stage 0x44 shows
        it): the run didn't answer, so don't pick a rung from it. Then the next-boot
        pass, and Corey's call between repeating with other sample times and reading
        from CPU7 (runs 2 and 3's arrangement, where WD2 read armed with CPU0 down).
        Rows, in this order, each checked against the awake baseline first (`PHASE`'s
        awake value is unknown and could be 0 or 3, A1's last, and WD2's control
        reads 0 awake, so a word still at its awake value says nothing, whichever
        row it matches):
        - `PHASE`, the `HS` words, the state word and WD2's control all as awake: the
          commit started no sequence these registers show, or the sequences wait for
          CPU0 (a reset about 30 s after CPU0's deep WFI, not after the commit, says
          which; the next reader is then CPU7).
        - State word 0xa03 and WD2 armed with `PHASE` as awake: an A sequence ran its
          preamble and hasn't written a phase: A0's opening rounds, or a stall
          before A2's first phase write, at its read-back or the SMC doorbell
          0x290400910.
        - `PHASE` 4, `HS_A` bit 31 up, bit 24 clear: A2 at its first handshake, B2 in
          its opening segment or not running at all. The samples' gate bits say how
          far it got, if it's running, not whether it is: 0x2922c0044 bit 2 clear:
          B2's first poll isn't met (if bit 2 read 1 awake with every core running,
          this poll isn't the cores' idle state; if it read 0, it may be); bit 2 set
          and bit 3 set: at its second poll, which waits for bit 3 to clear (0xf114);
          0x2922c0040 bit 1 clear where it read 1 awake: B2 got past its own write of
          it (ops 1-6) and stopped before raising `HS_B` (if it read 0 awake, this bit
          says nothing). Bit 2 set, bit 3 clear and 0x2922c0040 bit 1 unchanged: B2
          hasn't started, or is in its opening delay or just before its first write;
          these bytes can't tell those apart, and an unchanged word doesn't prove B2
          never ran. Nothing else about the pair is reachable yet,
          and no rung on the ladder addresses this row: first rule out the read
          itself (the limits bullet; a reset near 30 s doesn't), then Corey's call. What sets
          the gate is a desk question, and if it proves a rollup of the cores or
          DISPLAY, the core and display rungs come back.
        - `PHASE` 4, `HS_A` bits 31 and 24 up: A2 is inside its p-state step, with
          DCS, the fabric or 0x28e20c400 not yet at A2's target (these bytes can't
          say which). The PMP owns DCS and the fabric here, so the PMP rung is the
          natural next step for those two; 0x28e20c400's role isn't shown.
        - `PHASE` 5, `HS_A` bit 31 up, bit 24 clear: A2 at its second handshake, B2
          somewhere in ops 33-229. SIO_CPU's word places it only as far as op 91,
          read against the word at entry 61's wait (the awake value won't do: bits
          27:24 went from 4 to f across an off SIO with no B2,
          `safe-journal-20261106T201952.txt` L5650, L6262). Target 0 is tested first
          (the last two cases below): the others are for a target that isn't 0, so
          0x0400024f is the early state, and 0x00000800 and 0x00000000 are target 0.
          If 27:24 weren't f at
          entry 61's wait (0x6005 bit 0 clear, the expected case, since entry 61
          writes 4 there): not f, B2 is before op 49; changed to f with actual not f,
          B2 wrote op 49 and op 50 isn't met (SIO next). If they already read f there
          (0x6005 bit 0 set), f with actual not f can't tell before op 49 from
          waiting at op 50, so it places nothing and picks no rung. Either way, f
          with actual f: op 50 passed, and B2 is at op 51, SIO's ASC
          word, or later: not the SIO rung. Target 0 with bit 11 set: B2 is at op 91,
          SIO_CPU's own power-down from its half-on state (SIO next, not the PMP).
          Target 0 with bit 11 clear: past op 91, op 50 met or its count expired
          (the format doesn't say): the stop is anywhere in ops 92-229 (the rest of
          SIO's subtree, PCIe, ANS or the PMP). These bytes can't say which, so the
          PMP rung on top is a judgment.
        - `PHASE` 7, `HS_A` bit 31 up, bit 24 clear: B2's last segment, the PMU
          command. (Bit 31 down and bit 24 clear: A2 is past its last handshake; see
          the next row.)
        - State word 1 with WD2's control 0 and `PHASE` 7: the pair finished (A2's
          close); the stop is later. State word 1 with WD2's control 4: A2 is past
          B2's End, at its read-back or closing SMC doorbell.
        - `PHASE` 6, 9, 0 or one of pair 1's, and not its awake value: a later
          sequence ran, so the entry pair finished, or the commit selects something
          else.
      - Its limits: CPU0 is up while it reads, for up to 25 s where run 5 had it up
        at most about 100 ms after the commit, so the read measures the engine with
        CPU0 up. T8140's author says the engine waits for the last WFI
        (t8140-sleep.c:2471) and that a core left awake holds it until WD2
        (:807-809); T8103's entries completed only once every core, the last
        included, reached its deep WFI (Naeem's mac27-hv try26-32, e1_hook.c
        L863-865). None of this is shown on T6000, where no run has read the engine
        with CPU0 up. A stop in this read can be the read's own, above all one at
        B2's opening gate, whose word is unidentified. A run with no samples and no
        next-boot pass can't settle that: run 5 already is that run (30.0-31.3 s).
        What says whether the sequences started at the commit: the reset's time
        against run 5's (they did if it's still about 30 s after the commit; they
        waited for CPU0 if it comes about 30 s after CPU0's deep WFI) and WD2's
        control and count in the samples. Neither clears a stop at B2's gate: A2
        arms WD2 before its first handshake, so a gate CPU0 holds gives the same
        reset and the same WD2 words. For that stop, the awake read of bit 2 (the
        `PHASE` 4 row) and the follow-up below; if the words don't survive the reset,
        it stays open. The next-boot pass can't clear the read by itself either: in a
        run that reached sample 2 (stage 0x43 or later), with the reset near 30 s it
        has at most about 5 s with every core down, so a gate that CPU0's WFI opens
        gets about 5 s to show it. Below that stage the time with every core down is
        unknown and may be nearly all of the 30 s. If `PHASE`, the `HS` words and the
        state word differ from the awake pass, so they survive the reset, the
        follow-up is a plain `--m1-hold` after `recfg-peek --position` in one safe
        boot and `--position-after` in the next boot: every core down for the full
        30 s, with no new byte or address. That's another run, so Corey's call. If a
        sample's bytes never land, that's no
        reading, not a result: CPU0 can die in its wait, up to 25 s under the E
        complex CPU1 armed, or raw SPMI can fail. Sample 1 alone (a run that ends at
        stage 0x42 or 0x43) is no answer either: only 0x44 and 0x45 say whether a read
        failed, and one sample can't tell a stop from slow progress. Don't pick a rung
        from it.

      1. **M1 run 4: the PMU's RTC alarm** (ran 2026-11-08, `e1_hook alarm=1`,
         `pkexec e1-hook/run-floor --m1-alarm`: stage 0x5f, 0x6016 = 0xbd,
         the reset at about 30 s; the armed alarm survived it), written between the first
         commit and the other two. macOS does it on T8103 (mac27-hv README
         L88-91);
         DeepIdle reports the alarm after the commit from DJ's T8140 trace
         (worklog L2585, L2610; it doesn't say how many commit writes there
         are, or whether any follow the alarm), and its decode of macOS 13.5
         has T6020 re-program the alarm
         after quiesceHW (a static decode, not a trace). Every completed
         T8103 Linux entry has it. Only this Mac's run 4 has written it after
         the commit, between the commit's first write and the other two (run 4,
         with nub-spmi0's enables all 0, and it still took the reset); T6020
         armed it before the suspend (L2741), and runs 1-3 never armed it.
         Against it: macOS's try41 had the alarm and still took WD2's reset
         (README L370-373), so it isn't enough by itself (run 4: nor on T6000
         with its line off), and whether it's needed is untested on every
         SoC (run 4 can't say: an entry that doesn't complete looks the same
         either way). A cheap test of a low-prior cause.
         - Corey OK'd its PMU writes on 2026-11-07: 0x14c0 (the event,
           written back if set), 0x140c (now + 3600 s), 0x14c2 (0), 0x1401
           (0x41), and 0x1401 back to 0x01 at the next boot. No new MMIO, no
           SEP message, no never-write address.
         - **Its shape, Corey's pick of 2026-11-08:** `pmgr_late` + the
           alarm with no observer, CPU7 released before the commit as in run
           1. That is the shape of every completed
           T8103 *Linux* entry (cores down before the commit, CPU0 alone doing
           commit, alarm, commit twice, WFI): a lab choice, not a move toward
           macOS, whose own entries keep every core up to the commit (rung
           2). Two changes against run 3, so it's cumulative; on a reset it
           clears the alarm and CPU7's staying up as sole blockers in one
           run (run 4, a reset: both, on the assumption that the alarm's
           commands and the post-commit acks are harmless. Run 1, CPU7 down
           with no alarm and no `pmgr_late`, had already reset; run 4 extends
           that to `pmgr_late`; run 3 without the observer and without the
           alarm is still unrun). (The strict way, one change at a time, was
           run 3 without the observer first, then the alarm.)
         - The build: `alarm=1` (with `m1=1 pmgr_late=1`, no `observe`). In
           step 9: commit once, dsb; then over raw polled SPMI, only if step
           8's RTC read worked: read 0x14c0 and, if it read non-zero, write
           that byte back; write 0x140c (4 bytes LE) = step 8's RTC second +
           3600 (the RTC's own seconds, no offset); 0x14c2 = 0; 0x1401 =
           0x41; then commit twice more, dsb, stage 0x5f, ack nub-spmi0's
           words, and step 10. The helper stops at the first failure, flushes
           the FIFO and still writes the other two commits, so a failed alarm
           leaves a `pmgr_late` run without the observer (not a repeat of
           run 3, whose CPU7 stayed up), with the failure recorded. Every SPMI
           command leaves a vector to ack before the deep WFI (Naeem's
           b6b2ea1d19e0), which is why 0x5f comes before the acks.
         - Breadcrumbs, in the OK'd bytes: stage 0x59 in place of step 8's
           0x58 (it announces that 0x6016 is the alarm's byte) and 0x5f after
           the third commit. 0x6016: bit 7 written, then 0x14c0 read (bit 0),
           its event was set (1), its echo acked or not needed (2), 0x140c
           (3), 0x14c2 (4), 0x1401 (5). 0xbd is all acked with no event, 0xbf
           all acked with one echoed.
         - Every `m1=1` load reads 0x1401 and refuses if any bit but 0 and
           1 is set (bit 6: armed). After an alarm run that means
           `m1-crumbs --clear`, which
           disarms it; one macOS left armed shows in `pmu-alarm status`, and
           clearing that isn't in the 11-07 OK. `m1_pmu_ok` gains exactly
           these accesses. `m1-crumbs` prints 0x1401, 0x140c, 0x14c0 and
           0x14c2 before it disarms (any value raw), says whether 0x140c is
           the commit's second + 3600, and disarms only an alarm that's the
           run's: stage 0x59 or 0x5f, with 0x140c the commit's second + 3600
           (or, if that second was lost, 0x6016 saying 0x1401's write was
           acked). An armed alarm it can't attribute stops `--clear` with the
           breadcrumbs kept.
         - How to read it:
           - Stage 0x5f with 0x6016 = 0xbd or 0xbf means the alarm's writes
             went through and all three commit writes were sent: the run
             counts. Stage 0x59 with those bytes is inconclusive: the alarm's
             commands were acked (0x140c = the commit's second + 3600
             corroborates it), but nothing records the two commit writes
             after them, and 0x5f comes after those. Most likely only that
             crumb was lost; repeat the run before reading a reset as a
             negative. A partial byte, stage 0x59 with 0x6016 = 0, or a wrong
             0x140c at the next boot: repeat it.
           - The next boot's 0x1401 is a separate fact, once 0x6016 says its
             write was acked. 0x41 (0x03 if it fired) means the armed alarm
             survived the reset. 0x01 with 0x140c right means the reset or
             the boot firmware cleared it (new; the run still counts), or,
             past the alarm's time, that it may have fired (T8103's fired
             alarm reads 0x01). `m1-crumbs` says which. (Run 4, 2026-11-08:
             0x41, 0x140c = 188497 = the commit's second + 3600: the armed
             alarm survived the reset and the boot; `--clear` set 0x1401 back
             to 0x01.)
           - A reset at about 30 s: the alarm written between the commits,
             with nub-spmi0's enables all 0, doesn't complete the entry,
             assuming its own commands are harmless. (Run 4: this case, with
             CPU7 down before the commit and no observer; its own commands
             include the SPMI commands after the first commit and the
             post-commit acks.) That doesn't test the
             alarm with its line enabled: every completed T8103 run had word
             6 = 1 or word 0 bit 2 set (apple-s2r.c L420-436). A later variant
             could set EN(0) = BIT(2) in step 7 (a new value in a register
             step 7 already writes, no PMU byte), and a fired alarm could
             then wake the SoC at +3600 s. The alarm stays in later runs: it
             moves toward macOS.
           - Dark past 2 minutes: a candidate; BQCC decides. Leave it at
             least 30 minutes, and end it before about 55: if the alarm wakes
             the SoC at +3600 s, the wake would land in m1n1 with WD1 off and
             no resume path, and the Mac would hang, at an unknown draw,
             until the power key.
             In the next boot: `m1-crumbs`, then `pkexec m1-crumbs --clear`
             (a PMU write can't change BQCC), then the reading. Then
             attribute it: run 3 without the observer (`--m1-late-noobs`, to
             build then; no module change).
           - A reset well away from 30 s: new; read everything else first.
      2. **Every core held through the commit** (ran 2026-11-08, M1 run 5,
         `e1_hook hold=1`, `pkexec e1-hook/run-floor --m1-hold`: stage 0x5e and
         the bytes of "the expected case" below, the reset at 30.0-31.3 s; XNU's
         global sleep on H13; RESEARCH.md, "After M1 run 3", "After M1 run 4" and
         "M1 run 5"). Each parked
         core writes its own stop bit, as in runs 1 and 4 (CPU1-6 in runs 2
         and 3), and holds, spinning, until CPU0 lets go after the third
         commit write (Naeem's
         reading of the T8103 traces has each secondary writing its own bit,
         about 40 ms before the commit, bd01a988d309; CPU0 writing CPU7's bit
         in `observe=1` was this replay's choice); then each arms ACC_OVRD and
         takes its deep WFI. Same addresses, no new PMU byte, toward macOS, so
         it needs only Corey's go. Naeem's newest commits do this on T8103,
         with no result then (his run 11, 2026-11-08, the same no-wake: RESEARCH.md, "Related work"). Against it: Naeem's earlier T8103 Linux entries
         complete without it, and T6020's R11-R15 released their secondaries
         after the commit, R16-R17 before it, and all reset. Low prior (about
         1 in 15, judgment). The readout: CPU0 reads the others down after
         the release and goes last, since CPU7 as the observer would stay up
         through the commit in a way the rung is about (and `alarm=1` refuses
         the observer); a run without that readout comes after a clean one.
         Built and run (`e1_hook hold=1`, `pkexec e1-hook/run-floor --m1-hold`):
         the same recipe as run 4 (`m1=1 pmgr_late=1 alarm=1`, no observer) and
         this one change, plus CPU0's reading after the release (`hold_nowatch`
         removes it).
         - In step 6, CPU0 asks each core in turn (stage 0x31-0x37 by its place
           in the order) and waits up to 10 ms for it to say held: the core
           clears its fast IPI and AIC events, records ISR_EL1, writes its own
           stop bit, says held and spins, every exception masked, on a flag in
           memory. After the third commit write, stage 0x5b and the acks, CPU0
           sets the flag; each core clears its IPI and AIC events again,
           records ISR_EL1, says out, arms ACC_OVRD's deep sleep (every core,
           as XNU's `arm64_prepare_for_sleep()` does: the last-of-a-cluster
           rule was for cores going down under running siblings) and takes its
           deep WFI. CPU0 then reads each one's power state (up to 10 ms each,
           in the park's order) and PCPM0's and PCPM1's, records that, and
           takes its own deep WFI last. `--m1-hold-nowatch` skips the
           reading, the run to make once a watched one comes back clean. No
           new MMIO address and no new PMU byte.
         - Breadcrumbs, in the OK'd bytes: 0x6004 0x31-0x37 and 0x39, then
           0x5a (in place of run 4's 0x59) before the commit with the held mask in
           0x6007, 0x5b after the third commit, then 0x5c with 0x6005 = the
           cores read off after the release, 0x6012 = those that took the
           release, 0x6013 = those with an interrupt pending just before their
           deep WFI, 0x6014 as before with PCPM0's and PCPM1's bits read after
           the release, and 0x5e (0x5d: CPU0 had something pending just before
           its own WFI). The alarm's 0x6016 as in run 4. Only the commit
           second's low two bytes stay from 0x5c on: with the run's alarm
           compare value that still gives the whole second, at any age;
           without it, only within 18 h of the commit, and if those two bytes
           read 0 the second counts as lost and `m1-crumbs --clear` goes by
           0x6016's acks.
         - How to read it:
           - The expected case: a reset at about 30 s with stage 0x5e, off
             0xfe, held 0xfe, 0x6012 0xfe, 0x6013 0, the PCPM bits set, `qto`
             0x50, 0x6016 0xbd and the alarm armed at the next boot. Every
             other core held through the commit, took the release and read
             off after it, and the entry still doesn't complete, with the
             stop bits written after the PMGR quiesce (step 5), where T8103's
             macOS writes them before it; T6000's order isn't traced. A
             later variant could write them at the park, before step 5 (no
             new register or byte). CPU0's own last step and the E complex's
             power-down stay unobserved. Then `--m1-hold-nowatch`, to rule
             out CPU0's reads after the release; its last stage is 0x5b by
             design, with 0x6016 = 0xbd and parked and held 0xfe. (Run 5: this
             case.)
           - A core held but not read off: the hold broke its power-down
             (0x6013 says if it had something pending). A core in 0x6007
             but not 0x6012 never took the release; 0x6013 says nothing
             about it.
           - Not held at 0x39 or 0x5a: it hadn't said so within 10 ms, and
             CPU0 goes on to the commit regardless; expect the usual reset,
             but a dark hang (R20) is possible.
           - PCPM bits clear with every core off: a P complex didn't go down.
           - A stop at 0x31-0x37, 0x39, 0x5a or (in a watched run) 0x5b says
             where the breadcrumbs stopped, not that the entry stopped: raw
             SPMI stops at its first error and CPU0 goes on, and a watched
             CPU0 could have died during its watch, under the E complex CPU1
             armed. 0x5a with 0x6016 = 0xbd is the same inconclusive case as
             0x59 was.
           - Dark past 2 minutes: a candidate. Leave it at least 30 minutes,
             end it before about 55 (the armed alarm), then `m1-crumbs`,
             `--clear` and the BQCC reading. BQCC alone decides whether the
             entry completed; no stage can exclude it.
           - A reset well away from 30 s: new; read everything else first.
         - Could ride along: entries 2-6 (WD0's control and the four +0xa00
           masks), which `pmgr_late` still sends before the keys in
           maralcbr's lab order. Toward macOS, no new write, low prior.
      3. **The PMP out of the entry.** Its idle pair (SetAPPower, then
         SetIOPPower 0x201, once each: a doubled SetAPPower crashed T6020's
         PMP), then its CPU stopped (the ASC's RUN bit, 0x28ec00044), as
         macOS does before quiesceHW. Or a boot where it never starts
         (`module_blacklist=apple_pmp`, after a pre-check boot: it costs
         the GPU and maybe the panel, and changes DCS handling). Every
         completed T8103 Linux entry ran with no PMP firmware or with it
         idled. Naeem's run 9 idled it between `slpw` and `slpa`
         (malik-na/linux-aurora `m1power/s2r-pmp`), while macOS's T6020 trace
         sends the pair right after `slpa`; interrupts are off from step 1,
         so here it goes before step 1 or over a polled path. On T6000 the
         PMP owns DCS, which the table lowers. Before the SRAM decode, the
         highest prior of the rungs that need a new OK (judgment; rung 5 leads
         now), but T6020 idled the PMP and
         still reset, and no R-run stopped its CPU. A new PMP message and an
         ASC write: Corey's OK first. ps_pmp stays on the never-write list.
         After the SRAM decode: the entry pair handles the PMP at ops 157-164,
         107 ops after SIO_CPU's wait, so if the engine stops at or before op
         50, a reset from this rung says almost nothing about the PMP. Where it
         goes: the order at the top of this list.
         OK'd by Corey on 2026-11-08, as asked: the idle pair, once each, and one
         write of 0x28ec00044 that clears RUN, only after the ASC reads idle.
         Built, to run (`e1_hook pmp_out=1`, on `hold=1`; `pkexec
         e1-hook/run-floor --m1-pmp`; `--m1-pmp-idle` adds `pmp_stop=0`, the
         idle pair alone).
         - K4, right after K3 with interrupts still on: `apple_rtkit_idle` on
           the PMP's RTKit, reached through its mailbox's drvdata (once:
           SetAPPower 0x201, then SetIOPPower 0x201, acks awaited, 1 s each);
           then, unless `pmp_stop=0`, CPU_STATUS (0x28ec00048) polled up to 10
           ms for macOS's idle mask (`status & 3`; the source is DeepIdle's
           notes on T6020's AppleASCWrapV4::_isIdle, deep-idle-research.md
           L982-984 and worklog L425-426, and this PMP is iop,ascwrap-v4 in the
           ADT too, but nothing has read this word on T6000 yet), and only if
           that's seen, one read-modify-write of CPU_CONTROL (0x28ec00044)
           clearing RUN (bit 4), read back. The load refuses if the PMP's
           driver isn't bound or its RTKit isn't running, and samples
           CPU_STATUS awake for 10 ms, logging its AND and OR. The acks come
           through RTKit's own workqueue, which no run has used after noirq:
           if the first ack doesn't come it times out at 1 s and ends the pair
           (so SetIOPPower may not have gone out), the byte says -ETIME, and
           the replay goes on with the PMP's state unknown.
         - Breadcrumbs: every stage byte from K4 on has bit 7 set, which says
           0x6015 is the PMP's byte (0x83 is K4 done): bit 7 K4 ran, bit 6 a core
           had an interrupt pending at its stop (the byte's old meaning, reduced
           to a bit), bits 5-4 the idle pair (0 returned 0, 1 -ETIME, 2 the
           firmware crashed, 3 another error), bit 3 RUN read 0 after the
           write, bit 2 RUN read 1 before it, bits 1-0 CPU_STATUS's low two bits
           when the poll ended. No new PMU byte.
         - How to read it, first the load log (it's in the journal saved
           before the suspend): the AND and OR of CPU_STATUS's reads awake. If
           the AND's low two bits are non-zero (`pmp_out: ... AND`, and a warning
           is logged), the word read idle by macOS's mask while the firmware ran,
           so 0x6015's bits 1-0 don't show the firmware went idle: the byte shows
           only RUN read 1 then 0. The expected case is stage 0xde (0x5e with bit 7), the
           hold run's bytes, and 0x6015 = 0x8d, 0x8e or 0x8f (acks came, idle seen,
           RUN read 1 then 0). If the reset still comes at about 30 s, the PMP's
           running isn't the sole blocker, and T6020's result (idled, reset)
           is repeated with its CPU stopped as well.
           - `--m1-pmp-idle`'s normal byte is 0x81-0x83: the pair acked and
             RUN left alone.
           - 0x85-0x87: RUN read 1 before the write and still 1 after it: not
             stopped. 0x89-0x8b: RUN was already 0 before the write, which
             nothing predicted.
           - 0x6015's bits 5-4 non-zero: the idle pair failed, so the run
             hasn't tested a stopped PMP (bit 4 alone, -ETIME: the first ack not
             to come ended the pair, the PMP's state unknown; bit 5 alone,
             the firmware had crashed by then; both, another error).
           - Bits 1-0 zero: never read idle by macOS's mask, so RUN wasn't
             cleared: the run idled the PMP and didn't stop it.
           - `qto` bit 0 newly set (0x51): DCS didn't settle with the PMP
             stopped, a new fact and not a failed run (the PMP owns DCS here,
             and step 5 lowers it after K4). A dark stall in step 5 reads 0x90.
             `--m1-hold`'s result is the comparison, so the hold run comes first.
           - Stage 0x02 with nothing after it: K4 didn't finish (CPU0 stalled or
             faulted in it; a fault restarts the Mac about 10 s later) or its
             kernel-path write of 0x83 failed; with 0x6015's bit 7 set, K4
             finished and only that write was lost. Stage 0x83 with nothing
             after it: K4 finished (0x6015 says how), then not all 7 cores
             parked or raw SPMI failed.
           - Dark past 2 minutes: a candidate, at least 30 minutes and end before
             about 55, then `m1-crumbs`, `--clear` and BQCC, as for the hold run;
             then attribute it (without the PMP, without hold).
         - What Corey's OK doesn't cover, from DJ's driver (a new OK if wanted):
           RUN cleared twice and with no idle gate (t8140-sleep.c:761-772,
           pmp-export.c:148-150; it ignores the status poll), a different status
           mask ((status & 0x22) == 0x22), and the mailbox's receive turned off
           before the stop (0x28ec08114). The report requests withdrawn first, as
           T8140 does, is an existing flag (`sleep-drain-pmp release 0xc 0xd`,
           used on 2026-10-29), but it's a second variable: Corey's pick.
      4. **Two unfinished transitions removed** (a probe, not a fix): skip
         table entries 58 (DISPLAY) and 61 (SIO_CPU), and keep their wait
         loops running, so `qto` should read 0x00. No new write. These are
         the only two macOS waits run 3 measured as unmet, and both unfinished
         states are this replay's. It moves away from macOS's resulting
         state (DISPLAY down, SIO_CPU on), so it isn't kept: a dark Mac means
         a stuck transition holds the engine (bisect with single skips, then
         make the state finish the way macOS does); a reset says only that
         the pending bits as such aren't the sole blocker.
      5. **SIO to macOS's state** (built into the combined rung above, with UART_P and
         SPI_P; Corey's OK of 2026-11-09): `ps_sio` (0x28e580180)
         on with genpd's own power-on word (0x0f00000f) just before entry 61,
         polled to actual f, then entry 61 and its wait as the table has
         them. A new PMGR write outside macOS's T6000 table. A hang here is
         dark at stage 0x10 (power key). After the SRAM decode this is the
         leading fix candidate (about 4 in 10 that SIO_CPU's wait, B2 op 50, is
         where the engine stops; judgment; RESEARCH.md), but T6020 had SIO on
         as far as its records go and still reset, so SIO on may be needed and
         isn't shown sufficient. `qto` bit 6 tells whether SIO alone meets
         entry 61's wait on the table's word (not whether B2 passes op 50, which
         asks for 0x0f00024f after the commit); this rung's run keeps one
         position sample, at about 1 s (run 6: a core still up may hold B2's gate,
         so the sample detects a gate that opens regardless of the cores, and
         nothing more). If bit 6
         stays set, UART_P and SPI_P are next (Linux's device tree gives
         ps_sio_cpu four parents, and B1 raises those two with SIO): a further
         new PMGR write, Corey's OK. A possible way with no new MMIO, untested
         for this subtree: a wakeup-enabled device in SIO's subtree keeps it on
         through noirq (`GENPD_FLAG_ACTIVE_WAKEUP`, RESEARCH.md's Finding 3), or
         a one-boot test kernel with ps_sio always-on.
      6. **DISPLAY settled at the commit**, with Corey told first: on a test
         kernel, for one safe boot, the DCP firmware shut down and disp0's and
         dispext0's domains off at noirq (DeepIdle S6's design,
         `appledrm.test_sleep_off`, credit JJRPF; the always-on report@c and
         @d holds removed for that boot), e1_hook unchanged, so entry 58's
         wait reports, for the first time on any chip, whether DISPLAY's
         cluster settles with the chain off. T6020's display-off runs reset
         but never recorded that bit. Two of the words share ps_pmp's page;
         the never-write check stays. Not recommended: forcing the chain
         off from the hook. (DeepIdle's Y-run stalls were most likely
         unmapped pages, worklog L2614-2616, so that's untested; R6, with
         Linux turning the domains off itself, still reset.)
      7. **Fabric lanes to macOS's PS_AUTO 0**, after DeepIdle's R21 reports:
         0x1000030f to 0x28e080220 (AFNC1_LW2), 0x28e580160 (AFNC2_LW1) and
         0x28e080320 (APCIE_GP_SYS), after entry 61 and before 62. New PMGR
         writes: Corey's OK first. e1_never_write still refuses 0x28e0802d8,
         which shares a page with two of them.
      - Beside the ladder (Corey's OK of 2026-11-08; **done 2026-11-08**, the
        first 64 KiB, stages 1-4, in run 5's safe boot: RESEARCH.md, "The
        engine's reconfig SRAM"): the engine's reconfig SRAM, read-only, the
        one step that could read what it waits for rather than guess. `--rest`
        (stage 5) as built reads only 0x10000-0x13fff: its end comes from the
        16 table-A words, so it should cover B3's end (inferred: no End word by
        0xffff, and the next pointer target is 0x102e0) and covers 9 of the 37
        pointer targets past 64 KiB, not the other 28 (0x140c0-0x33160). Reading
        those needs a
        code change to its bound first. It isn't needed for the position
        read. `pkexec e1-hook/recfg-peek`
        runs stages 1-4, each saved before the next reads anything:
        0x2925c0200 and its lock 0x2925c0214 (analogues of PongoOS's table
        offset register and lock by the commit's shift, inside the ADT's
        window 0x2925c0000 + 0x14000); one word of 0x292f00000; a table check
        (16 words at SRAM + the offset register, each an address >> 4, at
        least 4 inside the SRAM, or stop); the first 0x10000 bytes.
        `--rest`, stage 5, reads on to the last sequence + 0x10000, capped at
        0x70000: only after stage 4's dump is decoded, because it's the read
        most exposed to a smaller SRAM (T8103's is 128 KiB). Naeem dumped and
        decoded T8103's (0x23df00000, 128 KiB, 12 sequences; linux-s2r README
        L99-104). The basis for T6000's address (inferred; RESEARCH.md, "After
        M1 run 4"): macOS's `carveout-memory-map` has region-id-29 and
        region-id-36 both at 0x292f00000, 0x70000 bytes (no node's `reg` covers
        it, their names are empty, and being listed doesn't make it safe to
        read: the map lists MMIO too), and PongoOS's table has T8012's and
        T8015's at AON + 0xf00000, as T8103's is; but the AON block isn't a
        same-offset copy of T8103's (the commit is +0x2c4000 on T8103 and
        +0x5c4000 here), and PongoOS reads the table's offset from a config
        register (T8103's table is at SRAM + 0, Naeem's dump). An unmapped or
        unlisted AON address may SError or have read side effects, and a read
        isn't part of any run: in a safe boot of its own, or ahead of a run
        with the confound stated. Decoding it: PongoOS's recfg format, after a
        dump; the dumps stay out of the repo, which is public.
      - Riding along when bytes allow, reads only: WD2's raw count and bite
        after the commit (what the commit loads), and the commit page. If an
        observer run comes back: first-read buckets in microseconds with a
        first-sample bit, SIO_CPU's actual nibble in place of DCS's, and
        the fabric's p-state before the ClkGen park. AON perf group 0's
        state counters (0x2922b4000: AWAKE, SLP_S2R, DEEP_WAIT...; T6020 read
        them after an enable, worklog L1698-1712) are the only engine-side
        reading planned besides the position read (top of this list), and
        retiring the observer gives them up, but
        enabling them is a new AON write (Corey's OK) and CPU7 can't see past
        its own stop, so they may only ever show AWAKE.
      - After DJ's T8140 driver (read 2026-11-08), a free variant: the stop bits
        written at the park, before step 5, as T8140 and T8103's macOS do (no new
        register or byte), and `--m1-hold-nowatch`, since DJ's comment gives the
        cores about 33 ms from the complex words to the WFI (t8140-sleep.c:2381-2382)
        and this replay's waits and CPU0's watch are longer. `--m1-hold-nowatch` is
        built (rung 2) and unrun; the stop bits at the park aren't built.
      - After the SRAM decode, a free variant: one commit write. macOS's T6000
        table writes the commit once (entry 73); this replay writes it three
        times, Naeem's T8103 recipe (e1_hook.c L2339-2345). What a second write
        of 1 does while the sequence is running isn't shown, and the position read
        can't show it: the three writes are at most about 0.4 ms apart, so a
        restart reads the same a second later as a first pass (`PHASE` 4, `HS_A`
        bit 31 up). This variant is the test. No new register. Not built.
      - Later, each with Corey's OK: SetAPPower 0x201 to the SMC right after
        `slpa` (T8103 completes with and without it, and T6020 sent it and
        still reset); the SEP's SLEEP message (it touches state the SEP
        shares with macOS; DeepIdle's R18 shows the SLEEP message alone
        isn't enough on T6020, and this Mac's SEP word already reads macOS's
        value); WD2 stopped after the commit, which breaks the recipe's
        documented rule (`e1_never_write()` doesn't enforce WD2) and can
        leave the Mac dark; maralcbr's other bits (the domains macOS has
        off, 8-10; the AOP's notices, 6; the internal PCIe ports, 13); CPM
        gating (read the 0x28e09c000 page first); XNU's per-core debug
        power-down before the deep WFI; anything on nub-spmi1. Dropped: the
        CPU-cluster targets written last (run 3 found EACC and PACC0 not
        stuck, so its trigger didn't fire).
  - **The code.** An out-of-tree module: our own, written from these
    findings and maralcbr's tables (maralcbr/linux is GPL-2.0, as part of
    the kernel). maralcbr ran the replay from macsmc-reboot at s2idle's
    `prepare_late`, a call that only links with the driver built into the
    kernel. The module registers its own s2idle ops for the same point (E1's
    first check). It sends the keys with
    the ordinary SMC write. By the code that still works there: both mailbox
    interrupts are `IRQF_NO_SUSPEND`, and neither the SMC nor its mailbox
    has a power domain. The SMC's atomic mode is one-way, so it's out. The
    alternative to the kprobe lookup is a kernel that exports
    `s2idle_set_ops`, but the safe boot only boots the regular kernel today.
  - **What this can't answer: waking.** A floor near 0.1 W would show that
    the sequence is right. The fix itself also needs the CPUs restarted and
    the devices resumed after the SoC loses power. DeepIdle does that through
    its own firmware (PSCI in m1n1), which is off limits to Claude here.
- [ ] **A6. Talk to the others before duplicating work.** Every post needs
  Corey's OK.
  - **maralcbr first:** asked on 2026-11-04
    ([#281](https://github.com/maralcbr/omarchy-mx-mac/issues/281#issuecomment-6630474430)).
    The request is for the 15.6.1 trace and the replay's results. It offers
    the PMU alarm fix (SPMI 192 and the event clears), and shares this Mac's
    reads. Waiting for a reply (none as of 2026-11-05); check it before
    starting A3 or A4.
  - DeepIdle: JJRPF answered #9 on 2026-11-05: the license (above), a go
    for upstreaming the alarm, and their `slpa` and CPU-park results (A5's
    ladder). A reply pointing them at maralcbr's post-`slpa` table waits for
    Corey's OK.
  - Asahi: Sven Peter's PSCI-via-EFI RFC covers T8103 only.

## The second computer

Decided on 2026-11-02: **Corey's Linux desktop** is the host for everything
up to the trace (A3 and A4). An Apple Silicon Mac is available, and comes in
only when a job needs one: the remote recovery for A5.

**On the Linux desktop, for the hypervisor trace (A4):**
- Python 3.9 or newer, with `pyserial` and `construct`.
- m1n1 built from source, main from 2026-10-16 or later. The host's
  proxyclient and the m1n1 binary must come from the same commit: the proxy
  protocol isn't stable. On an x86-64 desktop, build the binary either on the
  MacBook (native aarch64; clang/lld plus Rust's
  `aarch64-unknown-none-softfloat` target), or cross-compile it on the
  desktop.
- m1n1's udev rule (USB ID 1209:316d gives `/dev/m1n1` and `/dev/m1n1-sec`),
  with the user in the serial device's owning group (e.g. `uucp` or
  `dialout`): the rule only adds the links, no group.
- A USB-C data cable from the desktop to the MacBook's **DFU port**: the
  rear-left port, next to MagSafe. A-to-C works too. Connect directly, not
  through a hub. Charge the MacBook through MagSafe while tracing.
- Claude Code on the desktop, with this repo cloned.

**On the Mac, for remote recovery in A5:** macvdmtool, which only runs on an
Apple Silicon Mac. It gives a hard reset and a serial console without anyone
at the power key. It needs a USB-C cable to the same DFU port; the serial
console needs a SuperSpeed C-to-C cable.

**On the MacBook (A3)**, step by step with the session:
1. A second APFS volume with macOS 14.8.3 or 14.8.9. macOS 26.6.2 can't be
   the guest: it uses SPTM, and m1n1's hypervisor doesn't support that on M1.
   Check the free space in macOS first.
2. In that volume's recovery: `bputil -nkcas`, `csrutil disable`, and
   `kmutil configure-boot` with a bare m1n1, which always starts the proxy.

Boot policy is per volume, so Linux and the main macOS stay as they are. The
risk is picking the wrong volume in those commands. Apple's catalog no longer
lists 14.8.3, and an older installer may refuse to run on macOS 26; the Asahi
hypervisor guide links an archived installer.

## Track B: upstream the RTC alarm (in parallel, small)

- [x] **B1.** Why an awake alarm raised its IRQ 1 to 7 times while a sleep
  raised it once (#15). The cause is an RTC-core re-arm loop: `CLKM` lags the
  PMU's counter by about 6 ms, and the loop shows when the tick offset's
  fraction is under that. RESEARCH.md has the details. The fix in
  `rtc-alarm-test/rtc-macsmc-alarm.c` (arm a second later below 1/32 s of
  fraction) is verified on device: one IRQ per alarm. It goes into B2's
  rtc-macsmc patch.
- [ ] **B2.** Turn `rtc-alarm-test/` into patches against linux-aurora.
  - **Drafted (2026-11-04):** `patches/pmu-alarm-t600x/`, five patches on
    `integration/aurora` 396f2d63. Its README lists them and what was checked:
    applies, builds, DTBs, dt-schema, checkpatch. The working tree is
    `~/src/linux-aurora`, branch `pmu-alarm-t600x` (a shallow, sparse clone).
  - **Open:** boot a kernel built from the series. The kernel comes from
    #351's CI once a maintainer adds `ci:build` (Corey isn't on
    linux-aurora's vouch list). `test-kernel` installs it, and the test
    needs one reboot.
  - **Patch 5's tree can't boot with it yet.** `test-kernel` leaves out the
    package's DTBs, since m1n1's boot.bin takes the pacman-owned
    linux-aurora's trees for every boot. Putting patch 5's tree into boot.bin
    would also boot the regular aurora14 with it, and aurora14's SPMI
    controller, which lacks patch 1, then loses the PMU (RESEARCH.md, "First
    swap"). GRUB's `devicetree` can't stand in either: it swaps m1n1's tree,
    with the addresses m1n1 writes each boot, for a static one (the same
    problem as a saved tree).
  - So the boot test runs the CI kernel's own drivers (patches 1, 3 and 4),
    with patch 5 applied live by `pmu-alarm-dt.ko` alone, built for that
    kernel (CI keeps every `linux-aurora-*` package, so its headers should be
    there). `rtc-alarm-test/load` needs a mode for this: apply the tree, then
    reload the kernel's own `spmi_apple_controller`, `macsmc_reboot` and
    `rtc_macsmc`. Patch 5 stays checked by comparison: the J314s DTB matches
    the changeset property for property.
  - A boot with patch 5 in boot.bin and no test module waits for a
    linux-aurora release that carries patch 1.
- [x] **B3.** Posted with Corey's OK and his `Signed-off-by`:
  [omacom/linux-aurora#351](https://github.com/omacom/linux-aurora/pull/351)
  (2026-11-04). The branch is `pmu-alarm-t600x` on CoreyH/aurora-linux, the
  same fork network. It asks for `ci:build`, credits DeepIdle, and says the
  boot test will follow. Next: answer reviews, and do B2's boot test when the
  package exists.

## Track C: keyboard wake (once A is under way)

The internal keyboard can't wake the Mac on either kernel. spi-hid-apple's
wake code is compiled out (`IRQ_WAKE_SUPPORT` is never defined), and the
apple-gpio irqchip has no `irq_set_wake`. The results are on
omacom/linux-aurora#274 (issuecomment-6520008651).

## Watch

- The Touch ID/power key reported presses that woke the Mac with nobody
  touching it (two on 2026-11-02).

## Loose ends (Corey's call)

- The Omarchy 4.5.0 update left `/etc/mkinitcpio.conf.d/omarchy_hooks.conf.pacnew`:
  the local `omarchy_hooks.conf` was changed, so pacman didn't replace it.
  The pacnew has no HOOKS line, and the new `00-omarchy-hooks.conf` leaves
  this Mac's hooks alone (they have `asahi` and `encrypt`). So taking the
  pacnew as it is would fall back to `/etc/mkinitcpio.conf`'s HOOKS, which
  lack `plymouth`. The initramfs builds and boots as it is; leave it until
  someone checks what Omarchy intends.

- `/etc/systemd/system/omarchy-wifi-resume-fix.service` fails on every
  resume, because its script is gone. Remove it?
- dotfiles:
  - `master` is 2 commits behind;
  - `chromium-flags.conf` and `shell.json` have uncommitted changes;
  - PRs #83 and #84 are open.

## Session hygiene

- End a session by updating this file's checkboxes and "Where things stand"
  (the one-step-per-session rule was lifted on 2026-11-16).
- Hand web research and long reads to subagents. Keep their conclusions, with
  links, in RESEARCH.md.
