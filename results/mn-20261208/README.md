# Upstream's `main` with no local change, 7.3.0-s2rmn (2026-12-08)

What will ship, on this Mac: aurora-silicon/linux `main` at feebf517706c2f4a949c0e721aebc96719799718, which has
#3534 as merged (1c3d01e8), the gpio fix for the enclave (982105862, the node's second power domain and the
pin controller marked syscore) and 2108f150d (`T6000_PS_ATC1_COMMON` lowered at the commit).

- `build.sh`: the build, as run in `~/.local/share/sleep-drain/mn-20261208/` (it refuses a tree that isn't at
  that commit or has a local change, and a config that differs from `s2rhd`'s in more than the name). The
  config is `s2rhd`'s of 12-07 through `olddefconfig`: one line differs, `CONFIG_LOCALVERSION`. So the PM core's 60 s watchdog for device callbacks is in it, a config
  choice and not a source change.
- `package.sha256`: the package `direct/install-direct.sh s2rmn` installs.
- `bundle.txt`: the second stage it runs on, aura 1.0.0b20 with this build's own device trees.
  `bundle.sha256`: its hash alone, which the installer checks before it changes anything
  (`results/hd-20261207/bundle.sha256` is the same for `s2rhd`).

**What this kernel doesn't have:** our notes in the PMU (upstream has them off for T6000: `0x8308` keeps what
an earlier kernel left), the trace and its crumbs, the detail records, the 35 s wait for the enclave (5 s
here, and a request it doesn't answer is a panic again), the per-wake "sleep request read after" line.
`sleep-test trace` refuses on it. What a failed sleep leaves is the journal up to the entry and how the Mac
came back.
