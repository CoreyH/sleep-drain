# aurora-silicon/linux#3534 on this J314s, 2026-11-30

**Read this first:** four of the six morning runs in the table below (11:15, 11:42, 12:34, 13:1x) were made by
the test kernel without its modules, removed between runs by the system's `linux-modules-cleanup.service`.
`modules-per-boot.txt` shows which boots had them. The runs that count, with the afternoon's series
(`series.log`, `woke-145335.txt`, `woke-145653.txt`, `woke-145956.txt`): four wakes and one reset (12:49) of
the PR, one wake of the reference (13:56). `scripts/trial.sh` and `scripts/protect-and-setup-pr.sh` are the
afternoon's helper and the drop-in that protects a test kernel's modules. After those, twelve sleeps in a row
in one ordinary (not safe) boot of the same kernel, all woke: `direct-series.log` (the helper's own lines) and
`direct-series-kernel.txt` (that boot's kernel log, the lines of the sleeps). That makes 16 wakes in 17.
`night-20261130/` is the night that followed in the same boot: 17 hours on a lid close, woke on the lid, about
100 to 125 mW (the hook's two lines, the journal's, and the loop that was meant to run instead).
`s2rcf-20261201/` is the author's test branch (`7.3.0-s2rcf`), first boot, and in `lid-hang/` the one sleep of it
that didn't come back (a lid close; the notes read after, the hook's line, the journal's last lines).
`night-20261201/` is a second night on the PR's kernel (21.5 hours, woke on the lid). `night-20261202/` is a first
night on the test branch (17.5 hours, woke on the lid). `s2rcf-20261202/` is
eleven sleeps of the test branch with the alarm armed, 20 s to 59 minutes, all came back, nine by the alarm
and two by a key (`series.tsv`; `series.sh` ran them).
Its `lid/` is a 72-minute lid close that woke, `lid-charger/` the charger plugged in under a closed lid (a
clean wake, then the kernel's own re-entry refused by the SMC's prepare), `s2idle/` one s2idle sleep that woke.
`guard-path/` copies 12-01's lid close as `sleep-guard` made it (the suspend 32 s after the lid, the panel off
first; `s2rcf-20261201/lid-hang/journal-guard.txt` has that day's lines) with the charger: no hang.
`charger-20261203/` is 12-03's midday: the battery run down to 15% (`drain.sh`, `drain.log`) and 12-01's lid
close copied again on the test branch with the charger (run 1: woke, re-entry refused, awake under the lid);
then the PR's kernel: a plain lid close with the charger plugged in a minute later, twice (run 2 reset by
itself, run 5 dead until the power key; `run2-notes-after.txt`, `run5-notes-after.txt`, the journals end at
the entry), and between them two timed sleeps with the lid open (`run3-go.log` by the alarm, `run4-go.log`
by the charger). `boots.txt` and `sleep-drain.log.lines` (the hook's lines; `pre` without `post` for runs 2
and 5) place them.

Six first-of-boot deep sleeps with the PR's kernel (305ef36c, `7.3.0-s2rpr`, built from `linux-aurora`
7.3.0.aurora1's configuration), aura built unchanged from `aurora-nightly-20261128` (26c1a85) as the second
stage with that kernel's t600x device trees, the stock m1n1 v1.6.1 first stage, in a safe boot with
systemd's sleep targets masked. RESEARCH.md, "Upstream's PR on this Mac", has the reading.

| Start | Alarm | Kernel | Stage 2 | Result | Notes at 0x8308 after |
| --- | --- | --- | --- | --- | --- |
| 11:15 | 60 s | as the PR | aura | restart | (notes off) |
| 11:42 | 60 s | as the PR | aura + crumbs | restart | (notes off); `pmu-…T114701` |
| 12:13 | 120 s | notes on | aura + crumbs | **woke** (`woke-121307.txt`) | `a5 7e 03 01 00`; `pmu-…T122245` |
| 12:34 | 120 s | notes on | aura + crumbs | restart, under a minute after dark | `a5 7a 02 01 00`; `pmu-…T123616` |
| 12:49 | 60 s | notes on, `incomplete` noted | aura + crumbs | restart | `a5 7a 03 01 80`; `pmu-…T125123` |
| 13:1x | 60 s, 20 s after the last key | the same | aura + crumbs | restart, about 30 s after dark | `a5 7a 02 01 80`; `pmu-…T132258` |

- `kernel-notes-on.patch`: the local change to the PR's kernel for the last four runs: the PMU step notes on
  for T6000 (two conditions), and the `incomplete` mask written at offset 4 with bit 7 set, at step 0x7a.
- `aura-s2r-crumbs.patch`: a local debug change to aura's wake path, bytes to the PMU's 0x6008-0x600c. Only the
  one written at boot (0xa0 at 0x6008) ever landed, the woken run included: the writes on the wake path don't
  work as written, and their absence says nothing. Not for upstream.
- `pmu-*.txt`: the PMU's 0x6000-0x601f and the five note bytes at 0x8308, read in the regular boot after each
  run (`scripts/read-pmu.sh`). The other bytes of 0x8300-0x831f are something else's and are left out.
- `scripts/`: the one-prompt root scripts used that day, as they were run (paths are this Mac's).
