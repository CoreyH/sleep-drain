# The dark-wake kernel, 7.3.0-s2rdw (2026-12-03)

RESEARCH.md, "Why the test branch stays awake under the lid", says what it is for.

- `kernel-dark-wake.patch`: everything changed against olivergreg/linux `test/t6000-s2r-commit-fixes` at
  c02b26ef. The notes-on patch as in s2rcf; in `drivers/mfd/macsmc.c` the fix (a dark wake counted on a board
  without a sleep policy); in `kernel/power/suspend.c`, `drivers/base/power/main.c`, `include/linux/suspend.h`
  and `drivers/soc/apple/sleep.c` the crumbs, local debug only and marked so.
  **Second build, 12-03 evening** (RESEARCH.md, "The trace's dry run ended in a panic"): the first build's
  full trace ended its dry run in a panic at the enclave's sleep request, so nothing is traced until
  `pm_dark_level` asks for it (`sleep-test trace LEVEL`), the dry run is asked for too, and
  `drivers/soc/apple/pm_shim.c` writes a detail record before each of the enclave's two panics. The first
  build's patch is this file at f1b4026.
- `build.sh`: how it was built (it refuses a tree that isn't c02b26ef with exactly that patch). The source
  and build tree are the PR's, reused, outside the repo; the Rust toolchain is pinned to the one the tree was
  configured with.
- `package.sha256`: of the package it made (`linux-s2rdw-7.3.0-s2rdw.pkg.tar.zst`, local);
  `direct/install-direct.sh` installs no other. Its t600x device trees are the same files as the PR's, so the
  aura bundle of 11-30 serves it.
