#!/usr/bin/python3 -I
"""Hardware-free checks for which directories sleep-drain-log prunes and which one sleep-drain-diff
takes as the latest snapshot: the hook's own prune function and the diff tool itself, against a temp
directory that other tools' directories share, as /var/log/sleep-drain does.

  python3 -I -B tests/sleep_drain_snapshots_test.py      (from the repo root)

On 2026-12-03 sixty directories of other tools (safe-saved-*, wd2-bite-*, recfg-peek-*) were there, all
sorting after a snapshot's date: the old prune, which kept the last sixty of everything, deleted every
snapshot as it was written.
"""
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOK = os.path.join(ROOT, "sleep-drain-log")
DIFF = os.path.join(ROOT, "sleep-drain-diff")
failed = 0


def check(cond, what, detail=""):
    global failed
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        failed += 1
        if detail:
            print("     " + str(detail))


def prune_fn():
    src = open(HOOK).read()
    m = re.search(r"^prune\(\) \{\n.*?^\}\n", src, re.S | re.M)
    if not m:
        sys.exit("can't find prune() in sleep-drain-log")
    return m.group(0)


def prune(snaps, keep):
    p = subprocess.run(["bash", "-c", prune_fn() + "prune\n"], env={"PATH": "/usr/bin:/bin", "SNAPS": snaps, "KEEP": str(keep)},
                       capture_output=True, text=True)
    return p.returncode, p.stderr


def names(d):
    return sorted(os.listdir(d))


OTHERS = [f"safe-saved-20261130T14{n:02d}00" for n in range(20)] + [f"wd2-bite-20261110T12{n:02d}00-check" for n in range(20)] \
    + [f"recfg-peek-20261110T13{n:02d}00-r{n}" for n in range(20)] + ["reading-20261118T090000", "2026-notes"]
FILES = ["direct-series.log", "safe-journal-20261130T145956.txt", "20261203T000000"]  # the last: a file, not a snapshot

# A root with a space in it: neither tool may split the paths it lists.
with tempfile.TemporaryDirectory(prefix="snaps test ") as tmp:
    for n in OTHERS:
        os.makedirs(os.path.join(tmp, n))
    for n in FILES:
        open(os.path.join(tmp, n), "w").close()
    snaps = [f"202612{d:02d}T120000" for d in range(1, 9)]
    for n in snaps:
        os.makedirs(os.path.join(tmp, n, "pre"))
        os.makedirs(os.path.join(tmp, n, "post"))

    rc, err = prune(tmp, 60)
    check(rc == 0 and names(tmp) == sorted(OTHERS + FILES + snaps),
          "62 other directories and 8 snapshots, keep 60: nothing goes (the old prune deleted all 8 and two others)", err)
    rc, err = prune(tmp, 3)
    check(rc == 0 and names(tmp) == sorted(OTHERS + FILES + snaps[-3:]),
          "keep 3: the five oldest snapshots go, the newest three stay, no other directory or file is touched", err)
    os.makedirs(os.path.join(tmp, "20261209T120000 x"))
    os.makedirs(os.path.join(tmp, "20261209T1200001"))
    rc, err = prune(tmp, 1)
    check(rc == 0 and names(tmp) == sorted(OTHERS + FILES + snaps[-1:] + ["20261209T120000 x", "20261209T1200001"]),
          "names that only begin like a snapshot's aren't snapshots", err)
    rc, err = prune(os.path.join(tmp, "nowhere"), 1)
    check(rc == 0, "no directory at all: nothing to do, no failure", err)

    # sleep-drain-diff without an argument: the latest snapshot, not the last directory by name
    env = {"PATH": "/usr/bin:/bin", "SLEEP_DRAIN_SNAPS": tmp}
    p = subprocess.run(["bash", DIFF], env=env, capture_output=True, text=True)
    check(f"== suspend {snaps[-1]}," in p.stdout, "sleep-drain-diff: takes the latest snapshot among other tools' directories",
          p.stdout[:200] + p.stderr[:300])
    p = subprocess.run(["bash", DIFF, "wd2-bite-20261110T120000-check"], env=env, capture_output=True, text=True)
    check(p.returncode == 1 and "no complete snapshot for 'wd2-bite-20261110T120000-check'" in p.stderr,
          "sleep-drain-diff: a named directory that isn't a snapshot is refused as before", p.stderr[:300])
    for n in snaps[-1:]:
        os.rmdir(os.path.join(tmp, n, "pre"))
        os.rmdir(os.path.join(tmp, n, "post"))
        os.rmdir(os.path.join(tmp, n))
    p = subprocess.run(["bash", DIFF], env=env, capture_output=True, text=True)
    check(p.returncode == 1 and "no complete snapshot for ''" in p.stderr,
          "sleep-drain-diff: no snapshot at all: says so, takes no other directory", p.stderr[:300])

print("all ok" if not failed else f"{failed} failed")
sys.exit(1 if failed else 0)
