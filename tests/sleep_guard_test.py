#!/usr/bin/env python3
"""sleep-guard against a fake battery, a fake logind and stub systemctl, systemd-inhibit, sleep and date.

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
    # logind's three properties, from files
    "busctl": """#!/bin/bash
prop=${@: -1}
case $prop in
  LidClosed) v=$(cat "$T/lid") ; echo "b $v" ;;
  Docked) echo "b $(cat "$T/docked")" ;;
  BlockInhibited) [[ -e $T/logind-fails ]] && exit 1; echo "s \\"$(cat "$T/blocked")\\"" ;;
  *) exit 1 ;;
esac
""",
    "systemctl": """#!/bin/bash
echo "$*" >> "$T/systemctl.calls"
[[ $1 == poweroff ]] && exit "$(cat "$T/poweroff-rc")"
exit 0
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


def run(capacity=10, ac=0, lid="true", docked="false", blocked="", poweroff_rc=0, hour="12",
        mem_sleep="[s2idle]", open_at=None, logind_fails=False):
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(t + "/bin"); os.makedirs(t + "/bat"); os.makedirs(t + "/ac")
        for name, body in STUBS.items():
            with open(f"{t}/bin/{name}", "w") as f:
                f.write(body)
            os.chmod(f"{t}/bin/{name}", 0o755)
        files = {"bat/capacity": capacity, "ac/online": ac, "lid": lid, "docked": docked, "blocked": blocked,
                 "poweroff-rc": poweroff_rc, "hour": hour, "mem_sleep": mem_sleep, "sleeps": 0}
        if open_at is not None:
            files["open-at"] = open_at
        if logind_fails:
            files["logind-fails"] = ""
        for name, value in files.items():
            with open(f"{t}/{name}", "w") as f:
                f.write(f"{value}\n")
        env = {"PATH": f"{t}/bin:/usr/bin", "T": t, "SLEEP_GUARD_BAT": t + "/bat", "SLEEP_GUARD_AC": t + "/ac",
               "SLEEP_GUARD_MEM_SLEEP": t + "/mem_sleep", "SLEEP_GUARD_GRACE": "30",
               "SLEEP_GUARD_DAY_THRESHOLD": "15", "SLEEP_GUARD_NIGHT_THRESHOLD": "55",
               "SLEEP_GUARD_DAY_START": "7", "SLEEP_GUARD_DAY_END": "17"}
        p = subprocess.run(["/usr/bin/bash", GUARD], env=env, capture_output=True, text=True, timeout=60)

        def read(name):
            try:
                with open(f"{t}/{name}") as f:
                    return f.read().splitlines()
            except FileNotFoundError:
                return []
        return {"rc": p.returncode, "out": p.stdout, "err": p.stderr, "calls": read("systemctl.calls"),
                "inhibit": read("inhibit.calls"), "sleeps": read("sleep.args")}


OFF = "poweroff --check-inhibitors=no"

r = run()
check("low battery, lid closed, nothing blocking: the power-off is asked for past systemctl's check",
      r["calls"] == [OFF] and "powering off" in r["out"], repr(r))
check("  and the guard waits its grace first (15 sleeps of 2 s) and then waits for the power-off",
      r["sleeps"][:15] == ["2"] * 15 and r["sleeps"][15] == "infinity", repr(r["sleeps"]))
check("  and it held logind's lid handling", len(r["inhibit"]) == 1 and "--what=handle-lid-switch" in r["inhibit"][0]
      and "--mode=block" in r["inhibit"][0], repr(r["inhibit"]))
check("  and never asks with --check-inhibitors=yes, which refuses while a user is logged in",
      not any("check-inhibitors=yes" in c for c in r["calls"]), repr(r["calls"]))

r = run(blocked="shutdown:sleep")
# The fake suspend returns at once with the lid still shut, so the guard goes round again: by design, the
# same after a real suspend that ends with the lid closed.
check("a shutdown inhibitor is held: no power-off, a suspend instead, then a minute's wait",
      r["calls"] and set(r["calls"]) == {"suspend"} and "a shutdown inhibitor is held" in r["out"]
      and r["sleeps"][15] == "60", repr(r))

for b in ("handle-lid-switch", "sleep:idle:handle-lid-switch"):
    r = run(blocked=b)
    check(f"what blocks other things ({b}) doesn't stop the power-off", r["calls"] == [OFF], repr(r))

r = run(poweroff_rc=1)
check("the power-off fails: a suspend follows", r["calls"][:2] == [OFF, "suspend"]
      and "the power-off failed: suspending instead" in r["out"], repr(r))

r = run(logind_fails=True)
check("logind's inhibitors can't be read: the power-off is still made", r["calls"] == [OFF], repr(r))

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
r = run(mem_sleep="[s2idle] deep")
check("deep offered but s2idle selected: the guard works", r["calls"] == [OFF], repr(r))

print(f"{'FAILED' if fails else 'passed'}: {fails} failures")
sys.exit(1 if fails else 0)
