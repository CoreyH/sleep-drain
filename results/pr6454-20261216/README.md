# aurora-silicon/linux#6454 at its head, 7.3.0-s2r6454 (2026-12-16)

For that pull request's hardware row on this Mac: aurora-silicon/linux at
be6a2431c6809e16c46307de696e007f39b0a855, the head of #6454 ("soc: apple: sleep: require apple_sep on T6000
deep sleep": `main` of 12-15 with `.require_enclave = true` on `t6000_sleep_soc`), with no local change. The
pull request's CI compiles and publishes no package, so this is a local build, as `s2rmn` was.

- `build.sh`: the build, as run in `~/.local/share/sleep-drain/pr6454-20261216/` (it refuses a tree that isn't
  at that commit or has a local change). The config is `s2rmn`'s through `olddefconfig`; `config.diff` is what
  differs from it: the name, and four symbols `main` added since 12-08, at their defaults
  (`APPLE_PMP_T8103=m`, three `CAPTURE_PRIVACY` ones). So the PM core's 60 s watchdog for device callbacks is
  in it, a config choice of ours and not a source change. 17 min 48 s at five jobs, niced.
- `finish.sh`, `bundle.txt`: the second stage it runs on. `package.sha256`, `bundle.sha256`: what
  `direct/install-direct.sh s2r6454` installs, checked before it changes anything.
- The runs, 2026-12-16, lid open, on battery, one request each (RESEARCH.md, "The #6454 row"):
  - `nosep-*`: the boot of 13:11:58 with `module_blacklist=apple_sep`. `sleep-test nosep 30`: the enclave's
    two words as on 12-15, then the write of `mem` failed with "No such device" after 1 s and the driver's
    "refused: apple_sep is not bound" line. Exit 0.
  - `go-*`: the boot of 13:16:04 with the driver bound. `sleep-test go 30`: woke after 31 s, boot object
    resumes 0 -> 1, wake source `NUB.SPMISw3IRQ` (the PMU RTC's alarm). Exit 0.
  - `*-run.txt` is the helper's output, `*-cmdline.txt` the boot's command line, `*-kernel.txt` the kernel's
    lines from the journal (its times, not the kernel's; UUIDs and the build host taken out).

**What this kernel doesn't have:** anything of ours. No notes in the PMU, no trace, no records
(`sleep-test trace` refuses on it). What a failed sleep leaves is the journal up to the entry and how the
Mac came back.
