#!/usr/bin/env python3
"""sleep-guard against a fake battery, a fake logind (busctl) and stub systemctl, systemd-inhibit, systemd-analyze, sleep and date.

Each case fills a scratch directory, runs the real script until its stub `sleep` has been called 40 times (or
once with `infinity`), and checks what it asked systemctl for and what it printed. Run: python3 -I -B tests/sleep_guard_test.py
"""
import os
import subprocess
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GUARD = os.path.join(REPO, "sleep-guard")

STUBS = {
    # logind: two properties from files, and the power-off method, whose status a case sets
    "busctl": """#!/bin/bash
if [[ $2 == call ]]; then
  shift 2
  echo "$*" >> "$T/logind.calls"
  rc=$(cat "$T/poweroff-rc")
  ((rc == 0)) || echo "Call failed: Operation inhibited by \\"test\\"" >&2
  exit "$rc"
fi
case ${@: -1} in
  LidClosed) echo "b $(cat "$T/lid")" ;;
  Docked) echo "b $(cat "$T/docked")" ;;
  *) exit 1 ;;
esac
""",
    "systemctl": """#!/bin/bash
echo "$*" >> "$T/systemctl.calls"
exit 0
""",
    "systemd-analyze": """#!/bin/bash
[[ "$*" == "cat-config systemd/sleep.conf" ]] || exit 1
echo "# /etc/systemd/sleep.conf"
cat "$T/sleep.conf"
""",
    # the inhibitor: a real process to kill, and a record that it was taken
    "systemd-inhibit": """#!/bin/bash
echo "$*" >> "$T/inhibit.calls"
exec /usr/bin/sleep 600
""",
    # time doesn't pass: count the calls, open the lid at the call a case names, end the guard at the 40th
    "sleep": """#!/bin/bash
n=$(($(cat "$T/sleeps") + 1)); echo "$n" > "$T/sleeps"
echo "$1" >> "$T/sleep.args"
[[ -e $T/open-at && $n -ge $(cat "$T/open-at") ]] && echo false > "$T/lid"
if [[ $1 == infinity || $n -ge 40 ]]; then kill -TERM "$PPID"; fi
exit 0
""",
    "date": """#!/bin/bash
[[ $1 == +%H ]] && { cat "$T/hour"; exit 0; }
exec /usr/bin/date "$@"
""",
}

fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else "  " + detail))
    if not ok:
        fails += 1


def run(capacity=10, ac=0, lid="true", docked="false", poweroff_rc=0, hour="12",
        mem_sleep="[s2idle]", open_at=None, sleep_conf="[Sleep]\n#MemorySleepMode=", sep="bound"):
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(t + "/bin"); os.makedirs(t + "/bat"); os.makedirs(t + "/ac")
        if sep != "not loaded":
            os.makedirs(t + "/apple_sep")
            open(t + "/apple_sep/bind", "w").close()
        if sep == "bound":
            open(t + "/apple_sep/396400000.sep", "w").close()
        for name, body in STUBS.items():
            with open(f"{t}/bin/{name}", "w") as f:
                f.write(body)
            os.chmod(f"{t}/bin/{name}", 0o755)
        files = {"bat/capacity": capacity, "ac/online": ac, "lid": lid, "docked": docked,
                 "poweroff-rc": poweroff_rc, "hour": hour, "mem_sleep": mem_sleep, "sleeps": 0,
                 "sleep.conf": sleep_conf}
        if open_at is not None:
            files["open-at"] = open_at
        for name, value in files.items():
            with open(f"{t}/{name}", "w", encoding="utf-8") as f:
                f.write(f"{value}\n")
        env = {"PATH": f"{t}/bin:/usr/bin", "T": t, "SLEEP_GUARD_BAT": t + "/bat", "SLEEP_GUARD_AC": t + "/ac",
               "SLEEP_GUARD_MEM_SLEEP": t + "/mem_sleep", "SLEEP_GUARD_SEP_DRIVER": t + "/apple_sep",
               "SLEEP_GUARD_GRACE": "30",
               "SLEEP_GUARD_DAY_THRESHOLD": "15", "SLEEP_GUARD_NIGHT_THRESHOLD": "55",
               "SLEEP_GUARD_DAY_START": "7", "SLEEP_GUARD_DAY_END": "17"}
        p = subprocess.run(["/usr/bin/bash", GUARD], env=env, capture_output=True, text=True, timeout=60)

        def read(name):
            try:
                with open(f"{t}/{name}") as f:
                    return f.read().splitlines()
            except FileNotFoundError:
                return []
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr,
                "calls": read("logind.calls") + read("systemctl.calls"),
                "inhibit": read("inhibit.calls"), "sleeps": read("sleep.args")}


# logind's own power-off, flag 1 (SD_LOGIND_ROOT_CHECK_INHIBITORS): logind enforces the block inhibitors
OFF = "org.freedesktop.login1 /org/freedesktop/login1 org.freedesktop.login1.Manager PowerOffWithFlags t 1"

r = run()
check("low battery, lid closed: the power-off is asked of logind, which checks the inhibitors itself",
      r["calls"] == [OFF] and "powering off" in r["out"], repr(r))
check("  and the guard waits its grace first (15 sleeps of 2 s) and then waits for the power-off",
      r["sleeps"][:15] == ["2"] * 15 and r["sleeps"][15] == "infinity", repr(r["sleeps"]))
check("  and it held logind's lid handling", len(r["inhibit"]) == 1 and "--what=handle-lid-switch" in r["inhibit"][0]
      and "--mode=block" in r["inhibit"][0], repr(r["inhibit"]))
check("  and systemctl, whose check refuses while a user is logged in, isn't asked for it",
      not any(c.startswith("poweroff") for c in r["calls"]), repr(r["calls"]))

# The fake suspend returns at once with the lid still shut, so the guard goes round again: by design, the
# same after a real suspend that ends with the lid closed.
r = run(poweroff_rc=1)
check("logind refuses (a shutdown inhibitor) or the call fails: a suspend follows, then a minute's wait",
      r["calls"] and set(r["calls"]) == {OFF, "suspend"} and r["sleeps"][15] == "60"
      and "logind refused the power-off or it failed (Call failed: Operation inhibited" in r["out"]
      and "suspending instead" in r["out"], repr(r))
check("  and nothing skips logind's inhibitors (no flag 0x10, no systemctl poweroff)",
      all(c in (OFF, "suspend") for c in r["calls"]), repr(r["calls"]))

r = run(ac=1)
check("on the charger: nothing held, nothing asked", r["calls"] == [] and r["inhibit"] == [], repr(r))

r = run(capacity=15)
check("at the threshold (15% by day): nothing held, nothing asked", r["calls"] == [] and r["inhibit"] == [], repr(r))

r = run(capacity=14)
check("one under it: the power-off", r["calls"] == [OFF], repr(r))

r = run(lid="false")
check("lid open: the lid's handling is held, nothing asked", r["calls"] == [] and len(r["inhibit"]) == 1, repr(r))

r = run(docked="true")
check("docked: nothing asked", r["calls"] == [], repr(r))

r = run(open_at=5)
check("the lid opens during the grace: cancelled, nothing asked",
      r["calls"] == [] and "power-off cancelled" in r["out"], repr(r))

r = run(capacity=40, hour="22")
check("40% at 22h (night threshold 55%): the power-off", r["calls"] == [OFF], repr(r))
r = run(capacity=40, hour="12")
check("40% at noon (day threshold 15%): nothing", r["calls"] == [] and r["inhibit"] == [], repr(r))
r = run(capacity=40, hour="07")
check("40% at 07h, a leading zero in the hour: day, nothing", r["calls"] == [] and r["inhibit"] == [], repr(r))
r = run(capacity=40, hour="17")
check("40% at 17h: night, the power-off", r["calls"] == [OFF], repr(r))

for ms in ("s2idle [deep]", "[deep]"):
    r = run(mem_sleep=ms)
    check(f"deep sleep is the kernel's default ({ms}): the guard stands down at 10%",
          r["calls"] == [] and r["inhibit"] == [], repr(r))
for sep in ("not bound", "not loaded"):
    r = run(mem_sleep="s2idle [deep]", sep=sep)
    check(f"[deep] selected, the enclave's driver {sep}: deep is refused and s2idle follows, the guard works",
          r["calls"] == [OFF] and len(r["inhibit"]) == 1, repr(r))
    r = run(mem_sleep="[s2idle] deep", sleep_conf="[Sleep]\nMemorySleepMode=deep", sep=sep)
    check(f"  the same with MemorySleepMode=deep, the driver {sep}", r["calls"] == [OFF], repr(r))
    r = run(mem_sleep="s2idle [deep]", sep=sep, capacity=40)
    check(f"  and at 40% by day nothing is held, the driver {sep}", r["calls"] == [] and r["inhibit"] == [], repr(r))
r = run(mem_sleep="[s2idle] deep")
check("deep offered but s2idle selected: the guard works", r["calls"] == [OFF], repr(r))
for conf, deep in (("MemorySleepMode=s2idle", False), ("MemorySleepMode=s2idle deep", False),
                   ("MemorySleepMode=deep s2idle", True), ("MemorySleepMode=deep", True),
                   ("MemorySleepMode=standby", False), ("MemorySleepMode=standby s2idle", False),
                   ("MemorySleepMode=s2idle\nMemorySleepMode=deep", True), ("MemorySleepMode=s2idle\nMemorySleepMode=", True)):
    r = run(mem_sleep="s2idle [deep]", sleep_conf="[Sleep]\n" + conf)
    shown = conf.replace("\n", "; ")
    if deep:
        check(f"[deep] selected and sleep.conf has {shown}: the next suspend is deep, the guard stands down",
              r["calls"] == [] and r["inhibit"] == [], repr(r))
    else:
        check(f"[deep] selected but sleep.conf has {shown}: the next suspend isn't deep, the guard works",
              r["calls"] == [OFF], repr(r))
# The configured mode counts before the kernel's present selection, and blanks alone are no setting.
for ms, conf, deep in (("[s2idle] deep", "MemorySleepMode=deep", True), ("[s2idle] deep", "MemorySleepMode=deep s2idle", True),
                       ("[s2idle] deep", "MemorySleepMode=s2idle", False), ("[s2idle] deep", "MemorySleepMode=standby deep", True),
                       ("[s2idle]", "MemorySleepMode=deep", False),
                       ("s2idle [deep]", "MemorySleepMode=\t", True), ("s2idle [deep]", "MemorySleepMode= \t ", True),
                       ("[s2idle] deep", "MemorySleepMode=\t", False),
                       ("[s2idle] deep", "MemorySleepMode = deep", True), ("s2idle [deep]", "MemorySleepMode\t=\ts2idle", False),
                       ("s2idle [deep]", "MemorySleepMode=\tdeep\t", True),
                       # indented, as systemd accepts it; and only the [Sleep] section's assignments count
                       ("[s2idle] deep", "  MemorySleepMode=deep", True), ("s2idle [deep]", "\tMemorySleepMode = s2idle", False),
                       ("[s2idle] deep", "[Other]\nMemorySleepMode=deep", False),
                       ("s2idle [deep]", "[Other]\nMemorySleepMode=s2idle", True),
                       ("[s2idle] deep", "[Sleep]\nMemorySleepMode=deep\n[Other]\nMemorySleepMode=s2idle", True),
                       ("[s2idle] deep", "[Other]\nMemorySleepMode=s2idle\n [Sleep] \nMemorySleepMode=deep", True),
                       ("s2idle [deep]", "# MemorySleepMode=s2idle\n;MemorySleepMode=s2idle", True),
                       # a byte order mark before the header, which systemd drops and cat-config passes on
                       ("[s2idle] deep", "\ufeff[Sleep]\nMemorySleepMode=deep", True),
                       ("s2idle [deep]", "\ufeff[Sleep]\nMemorySleepMode=s2idle", False),
                       # one mark per file: a second one makes its line no assignment, here as for systemd
                       ("[s2idle] deep", "\ufeff[Sleep]\n\ufeffMemorySleepMode=deep", False),
                       # and a second file of the configuration has its own
                       ("[s2idle] deep", "[Sleep]\nMemorySleepMode=s2idle\n\n# /etc/systemd/sleep.conf.d/x.conf\n\ufeff[Sleep]\nMemorySleepMode=deep", True)):
    r = run(mem_sleep=ms, sleep_conf=conf if conf.startswith(("[", "\ufeff")) else "[Sleep]\n" + conf)
    shown = repr(conf)
    if deep:
        check(f"mem_sleep {ms!r}, sleep.conf {shown}: the next suspend is deep, the guard stands down",
              r["calls"] == [] and r["inhibit"] == [], repr(r))
    else:
        check(f"mem_sleep {ms!r}, sleep.conf {shown}: the next suspend isn't deep, the guard works",
              r["calls"] == [OFF], repr(r))

print(f"{'FAILED' if fails else 'passed'}: {fails} failures")
sys.exit(1 if fails else 0)
