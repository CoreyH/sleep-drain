#!/usr/bin/env python3
"""no-sep-row check and go, without root, a safe boot, /dev/mem or a suspend.

The script runs as it stands, as uid 0 in a bubblewrap user namespace, with its paths pointed into a scratch directory
through its NS_* variables. dmesg, rtcwake, sleep, systemd-inhibit (which notes its call and runs what it was given),
the reader of the two words and sleep-drain-safe are stubs; each
appends its call to one log together with what the file standing in for /sys/power/state held at that moment, which is
how the order of "go" is read. The write of mem returns at once here: a regular file takes it.

    python3 -I -B tests/no_sep_row_test.py
"""
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, ".."))
TOOL = os.path.join(ROOT, "no-sep-row")
PMU = "apple-pmu-rtc 2920a1300.spmi:pmic@f:rtc"
DEFAULT = "[    1.300000] apple-sleep 28e080000.sleep-controller: deep sleep is the default: boot object resumes 0\n"
AVAILABLE = "[    1.300000] apple-sleep 28e080000.sleep-controller: deep sleep available, not the default: boot object resumes 0\n"
BASE = "[    0.500000] an early line\n" + DEFAULT + "[    2.000000] PM: a line from before the run\n"
AFTER = ("[  100.100000] PM: suspend entry (deep)\n[  100.300000] nvme nvme0: an unrelated line\n"
         "[  131.000000] apple-sleep 28e080000.sleep-controller: back from sleep, boot object resumes 0 -> 1\n[  131.100000] PM: suspend exit\n")
WORDS = ("0x28e580c00 reading...\n0x28e580c00 = 0x1f0000ff  SEP power word: target f, actual f, auto f\n"
         "0x28e0cc200 reading...\n0x28e0cc200 = 0x00000004  sep-pg: wait bit (2) set\n")
CMDLINE = "root=UUID=aaaa rw quiet module_blacklist=apple_sep sleepdrain.safe\n"
fails = 0


def check(ok, what, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        fails += 1
        if detail:
            print("     " + str(detail).replace("\n", "\n     "))


def write(path, data, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(data)
    os.chmod(path, mode)


def stub(t, name, body):
    write(f"{t}/bin/{name}", "#!/bin/bash\n" + body, 0o755)


def add_rtc(t, base, name, wake="enabled", dev=True):
    write(f"{t}/rtcclass/{base}/name", name + "\n")
    if wake is not None:
        write(f"{t}/rtcclass/{base}/device/power/wakeup", wake + "\n")
    if dev:
        write(f"{t}/dev/{base}", "")


def setup(t):
    for sub in ("bin", "calls", "run", "sepdrv", "dev", "out", "fw", "bat", "ac"):
        os.makedirs(f"{t}/{sub}")
    write(f"{t}/run/active", "")
    write(f"{t}/proc-cmdline", CMDLINE)
    write(f"{t}/blacklist", "apple_sep\n")
    write(f"{t}/mailbox-node", "x")
    write(f"{t}/mem_sleep", "s2idle [deep]\n")
    write(f"{t}/state", "")
    write(f"{t}/pm_test", "[none] core processors platform devices freezer\n")
    write(f"{t}/stats/success", "1\n")
    write(f"{t}/stats/fail", "0\n")
    write(f"{t}/klog-base", BASE)
    write(f"{t}/klog-after", AFTER)
    write(f"{t}/words-out", WORDS)
    write(f"{t}/fw/asahi,os-fw-version", "13.5\0")
    write(f"{t}/fw/asahi,system-fw-version", "26.6.2\0")
    write(f"{t}/bat/capacity", "64\n")
    write(f"{t}/bat/status", "Discharging\n")
    write(f"{t}/ac/online", "0\n")
    add_rtc(t, "rtc0", "macsmc-rtc macsmc-rtc", wake=None)
    add_rtc(t, "rtc1", PMU)
    log = f'echo "$(basename "$0") $* | state=$(cat {t}/state 2> /dev/null)" >> {t}/calls/log\n'
    # dmesg: the log from before, the mark if one was written, and what followed it once mem was written.
    stub(t, "dmesg", f"""[[ -e {t}/calls/fail-dmesg ]] && exit 1
cat {t}/klog-base
if [[ -s {t}/kmsg ]]; then sed 's/^/[   99.000000] /' {t}/kmsg; fi
if [[ $(cat {t}/state 2> /dev/null) == mem ]]; then cat {t}/klog-after; fi
exit 0
""")
    stub(t, "rtcwake", log + f"""[[ " $* " == *" -m no "* && -e {t}/calls/fail-arm ]] && exit 1
exit 0
""")
    stub(t, "sleep", "exit 0\n")
    stub(t, "systemd-inhibit", log + f"""[[ -e {t}/calls/fail-inhibit ]] && exit 1
while [[ ${{1:-}} == --* ]]; do shift; done
exec "$@"
""")
    # The reader: fail-words fails every call, fail-words-from holds the number of the first call that fails.
    stub(t, "words", log + f"""[[ -e {t}/calls/fail-words ]] && {{ echo "sep-words: /dev/mem: Operation not permitted"; exit 1; }}
n=$(($(cat {t}/calls/words-n 2> /dev/null || echo 0) + 1)); echo $n > {t}/calls/words-n
if [[ -e {t}/calls/fail-words-from ]] && ((n >= $(cat {t}/calls/fail-words-from))); then echo "sep-words: mmap: Input/output error"; exit 1; fi
cat {t}/words-out
""")
    stub(t, "save", log + f"""[[ -e {t}/calls/fail-save ]] && exit 1
[[ -e {t}/calls/fail-save-2 && $(cat {t}/state 2> /dev/null) == mem ]] && exit 1
exit 0
""")


def run(t, *args, root=True):
    env = {"PATH": f"{t}/bin:/usr/bin", "NS_SAFE_FLAG": f"{t}/run/active", "NS_PROC_CMDLINE": f"{t}/proc-cmdline",
           "NS_BLACKLIST": f"{t}/blacklist", "NS_SEP_MODULE": f"{t}/sepmod", "NS_SEP_DRIVER": f"{t}/sepdrv",
           "NS_MAILBOX_NODE": f"{t}/mailbox-node", "NS_MEM_SLEEP": f"{t}/mem_sleep", "NS_STATE": f"{t}/state",
           "NS_RTC_CLASS": f"{t}/rtcclass", "NS_DEV": f"{t}/dev", "NS_KMSG": f"{t}/kmsg", "NS_SAVE": f"{t}/bin/save",
           "NS_WORDS": f"{t}/bin/words", "NS_OUT_ROOT": f"{t}/out", "NS_FW": f"{t}/fw", "NS_BAT": f"{t}/bat", "NS_AC": f"{t}/ac",
           "NS_LOCK": f"{t}/lock", "NS_PM_TEST": f"{t}/pm_test", "NS_STATS": f"{t}/stats"}
    cmd = [TOOL, *args]
    if root:
        cmd = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--dev-bind", "/", "/"] + cmd
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)


def calls(t):
    """(call, state at that call) per line of the log."""
    p = f"{t}/calls/log"
    out = []
    for l in (open(p).read().splitlines() if os.path.exists(p) else []):
        what, _, st = l.partition(" | state=")
        out.append((what, st))
    return out


def raw(t, name):
    p = f"{t}/{name}"
    return open(p).read() if os.path.isfile(p) else None


def untouched(t):
    """Nothing written: no mem, no mark, no save, no alarm, no output directory."""
    c = [w for w, _ in calls(t)]
    return (raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg") and not any(w.startswith(("save", "rtcwake")) for w in c)
            and os.listdir(f"{t}/out") == [])


def scratch(fn):
    t = tempfile.mkdtemp(prefix="no-sep-row-")
    try:
        setup(t)
        return fn(t)
    finally:
        shutil.rmtree(t, ignore_errors=True)


def the_out(t):
    d = os.listdir(f"{t}/out")
    return f"{t}/out/{d[0]}" if len(d) == 1 else None


def happy():
    def body(t):
        r = run(t, "go")
        c = calls(t)
        names = [w for w, _ in c]
        check(r.returncode == 0, "go: exits 0 when the write of mem returns", r.stdout + r.stderr)
        want = ["systemd-inhibit", "words", "words", "words", "words", "save save", "rtcwake -d rtc1 -m no -s 30", "words", "words", "words", "save save", "rtcwake -d rtc1 -m disable"]
        got = [w if not w.startswith("save save") else "save save" for w in names]
        got = ["systemd-inhibit" if w.startswith("systemd-inhibit ") else w.strip() for w in got]
        check(got == want, "go: the inhibitor, the precondition's read, three reads, the save, the alarm, three reads, the save, the alarm off, in that order", got)
        inh = names[0] if names else ""
        check("--what=handle-lid-switch:sleep:idle" in inh and "--mode=block" in inh and inh.rstrip().endswith(f"{TOOL} go 30"),
              "go: runs itself under a blocking inhibitor of the lid switch, sleep and idle", inh)
        before = [st for w, st in c if w.startswith(("save", "rtcwake -d rtc1 -m no"))][:2]
        check(before == ["", ""], "go: the first save and the alarm come before mem is written", c)
        check(raw(t, "state") == "mem\n", "go: writes mem to the state file", raw(t, "state"))
        mark = raw(t, "kmsg") or ""
        check(mark.startswith("no-sep-row: go ") and "alarm in 30 s" in mark, "go: marks the kernel log", mark)
        out = the_out(t)
        check(out is not None and os.path.basename(out).startswith("nosep-"), "go: one output directory, nosep-<time>", os.listdir(f"{t}/out"))
        if out is None:
            return
        files = sorted(os.listdir(out))
        check(files == ["conditions.txt", "kernel-after.txt", "kernel-before.txt", "result.txt", "words-after.txt", "words-before.txt"], "go: its six files", files)
        cond = raw(t, f"out/{os.path.basename(out)}/conditions.txt")
        check("asahi,os-fw-version: 13.5\n" in cond and "asahi,system-fw-version: 26.6.2\n" in cond and "module_blacklist: apple_sep\n" in cond
              and "apple_sep loaded: no\n" in cond and "battery: 64%, Discharging\n" in cond and "charger online: 0\n" in cond,
              "go: the conditions name the firmware, the blacklist, the driver and the battery", cond)
        wb = raw(t, f"out/{os.path.basename(out)}/words-before.txt")
        check(wb.count("0x28e580c00 = 0x1f0000ff") == 3 and wb.count("0x28e0cc200 = 0x00000004") == 3, "go: three reads of both words before", wb)
        kb = raw(t, f"out/{os.path.basename(out)}/kernel-before.txt")
        check("deep sleep is the default" in kb and "an early line" not in kb, "go: the kernel's sleep lines from before, without the rest", kb)
        ka = raw(t, f"out/{os.path.basename(out)}/kernel-after.txt")
        check(ka.splitlines()[0].endswith(mark.strip()) and "back from sleep" in ka and "PM: suspend exit" in ka and "nvme" not in ka
              and "from before the run" not in ka, "go: the kernel's lines since the mark only, without unrelated ones", ka)
        res = raw(t, f"out/{os.path.basename(out)}/result.txt")
        check(res.splitlines()[1].startswith("WOKE: ") and "resumes 0 -> 1" in res and "suspend_stats: success 1, fail 0" in res,
              "go: the result is WOKE, with the driver's line and the suspend counts", res)
        saves = [w for w in names if w.startswith("save")]
        check(all(w == f"save save {out}" for w in saves), "go: both saves name the output directory", saves)
    scratch(body)

    def secs(t):
        r = run(t, "go", "45")
        check(r.returncode == 0 and "rtcwake -d rtc1 -m no -s 45" in [w for w, _ in calls(t)], "go 45: the alarm is 45 s ahead", r.stdout + r.stderr)
    scratch(secs)


def preconditions():
    def no_flag(t): os.remove(f"{t}/run/active")
    def no_word(t): write(f"{t}/proc-cmdline", "root=UUID=aaaa rw quiet module_blacklist=apple_sep\n")
    def word_after_sep(t): write(f"{t}/proc-cmdline", "root=UUID=aaaa rw module_blacklist=apple_sep -- sleepdrain.safe\n")
    def word_inside(t): write(f"{t}/proc-cmdline", "root=UUID=aaaa rw x=sleepdrain.safe sleepdrain.safe2\n")
    def no_blacklist(t): write(f"{t}/blacklist", "\n")
    def other_blacklist(t): write(f"{t}/blacklist", "foo,apple_sepx,xapple_sep\n")
    def loaded(t): os.makedirs(f"{t}/sepmod")
    def bound(t): os.symlink(f"{t}/dev", f"{t}/sepdrv/396400000.sep")
    def no_mailbox(t): os.remove(f"{t}/mailbox-node")
    def no_line(t): write(f"{t}/klog-base", "[    2.0] PM: something\n")
    def not_default(t): write(f"{t}/klog-base", AVAILABLE)
    def no_log(t): write(f"{t}/calls/fail-dmesg", "")
    def s2idle(t): write(f"{t}/mem_sleep", "[s2idle] deep\n")
    def no_deep(t): write(f"{t}/mem_sleep", "[s2idle]\n")
    def pm_test(t): write(f"{t}/pm_test", "none [core] processors platform devices freezer\n")
    def no_pmu(t): shutil.rmtree(f"{t}/rtcclass/rtc1")
    def two_pmu(t): add_rtc(t, "rtc2", "another pmu rtc")
    def no_wake(t): write(f"{t}/rtcclass/rtc1/device/power/wakeup", "disabled\n")
    def no_wake_file(t): os.remove(f"{t}/rtcclass/rtc1/device/power/wakeup")
    def no_node(t): os.remove(f"{t}/dev/rtc1")
    def no_words(t): os.remove(f"{t}/bin/words")
    def words_fail(t): write(f"{t}/calls/fail-words", "")
    def one_word(t): write(f"{t}/words-out", WORDS.splitlines(True)[0] + WORDS.splitlines(True)[1])

    cases = [("no safe-boot marker", no_flag), ("no sleepdrain.safe on the command line", no_word), ("sleepdrain.safe after --", word_after_sep),
             ("sleepdrain.safe only inside other words", word_inside), ("an empty module blacklist", no_blacklist),
             ("a blacklist of other names", other_blacklist), ("apple_sep loaded", loaded), ("a device bound to apple_sep", bound),
             ("no mailbox node", no_mailbox), ("no sleep driver line", no_line), ("deep available, not the default", not_default),
             ("no kernel log", no_log), ("s2idle selected", s2idle), ("no deep at all", no_deep), ("a suspend test selected", pm_test), ("no PMU RTC", no_pmu), ("two PMU RTCs", two_pmu),
             ("the RTC not a wake source", no_wake), ("the RTC with no wakeup file", no_wake_file), ("the RTC with no device node", no_node),
             ("no reader", no_words), ("a reader that fails", words_fail), ("a reader that returns one word", one_word)]
    for what, breakit in cases:
        def body(t):
            breakit(t)
            r = run(t, "go")
            check(r.returncode != 0 and untouched(t) and "nothing written" in r.stderr, f"go refuses and writes nothing: {what}", r.stdout + r.stderr + str(calls(t)))
            r = run(t, "check")
            check(r.returncode == 1 and untouched(t) and "  NO    " in r.stdout, f"check says so: {what}", r.stdout + r.stderr)
        scratch(body)

    def good_check(t):
        r = run(t, "check")
        check(r.returncode == 0 and untouched(t) and "  NO    " not in r.stdout and "0x28e580c00 = 0x1f0000ff" in r.stdout,
              "check: all hold, the words shown, nothing written", r.stdout + r.stderr)
    scratch(good_check)

    def no_pm_test_file(t):
        os.remove(f"{t}/pm_test")
        r = run(t, "check")
        check(r.returncode == 0 and "no suspend test to be selected" in r.stdout, "check: a kernel without pm_test passes that line", r.stdout + r.stderr)
    scratch(no_pm_test_file)

    def bound_with_module_link(t):
        os.symlink(f"{t}/dev", f"{t}/sepdrv/module")
        r = run(t, "check")
        check(r.returncode == 0, "check: the driver directory's module link alone isn't a bound device", r.stdout + r.stderr)
    scratch(bound_with_module_link)


def stops():
    def not_root(t):
        for a in (("check",), ("go",)):
            r = run(t, *a, root=False)
            check(r.returncode != 0 and untouched(t) and "root" in r.stderr, f"{a[0]}: refuses without root", r.stdout + r.stderr)
    scratch(not_root)

    for bad in ("4", "3541", "abc", "-5", "30s", "", "08", "0030", "35400"):
        def body(t):
            r = run(t, "go", bad)
            check(r.returncode != 0 and untouched(t) and calls(t) == [], f"go {bad!r}: refused, nothing written, nothing called", r.stdout + r.stderr)
        scratch(body)

    for good in ("5", "3540"):
        def body(t):
            r = run(t, "go", good)
            check(r.returncode == 0 and f"rtcwake -d rtc1 -m no -s {good}" in [w for w, _ in calls(t)], f"go {good}: accepted", r.stdout + r.stderr)
        scratch(body)

    def no_inhibitor(t):
        write(f"{t}/calls/fail-inhibit", "")
        r = run(t, "go")
        check(r.returncode != 0 and untouched(t) and [w for w, _ in calls(t) if not w.startswith("systemd-inhibit")] == [],
              "go: without the inhibitor nothing is read or written", r.stdout + r.stderr + str(calls(t)))
    scratch(no_inhibitor)

    for first_bad in ("2", "3", "4"):
        def body(t):
            write(f"{t}/calls/fail-words-from", first_bad)
            r = run(t, "go")
            names = [w for w, _ in calls(t)]
            check(r.returncode != 0 and raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg") and not any(w.startswith(("save", "rtcwake")) for w in names)
                  and "no baseline, no attempt" in r.stderr, f"go: a read that fails from the reader's call {first_bad} on leaves no baseline: no save, no alarm, no mem",
                  r.stdout + r.stderr + str(names))
        scratch(body)

    def unconfirmed(after, what):
        def body(t):
            write(f"{t}/klog-after", after)
            r = run(t, "go")
            names = [w for w, _ in calls(t)]
            out = the_out(t)
            res = raw(t, f"out/{os.path.basename(out)}/result.txt") if out else ""
            check(r.returncode == 4 and "UNCONFIRMED: " in res and "WOKE" not in res and names[-1].startswith("rtcwake -d rtc1 -m disable")
                  and len([w for w in names if w.startswith("save")]) == 2, f"go: {what} is UNCONFIRMED (4), saved, the alarm off", r.stdout + r.stderr + res)
        scratch(body)
    unconfirmed("[  100.100000] PM: suspend entry (deep)\n[  100.200000] PM: suspend exit\n", "a return of 0 with no driver line after the mark")
    unconfirmed("[  100.100000] PM: suspend entry (deep)\n[  131.0] apple-sleep 28e080000.sleep-controller: back from sleep, boot object resumes 1 -> 1\n",
                "a driver line whose count didn't rise")

    def old_line(t):
        write(f"{t}/klog-base", BASE + "[   50.0] apple-sleep 28e080000.sleep-controller: back from sleep, boot object resumes 0 -> 1\n")
        write(f"{t}/klog-after", "[  100.100000] PM: suspend entry (deep)\n[  100.200000] PM: suspend exit\n")
        r = run(t, "go")
        check(r.returncode == 4, "go: a \"back from sleep\" line from before the mark doesn't count", r.stdout + r.stderr)
    scratch(old_line)

    def extra(t):
        r = run(t, "go", "30", "40")
        check(r.returncode != 0 and untouched(t), "go with two arguments: refused", r.stdout + r.stderr)
        r = run(t, "check", "x")
        check(r.returncode != 0 and untouched(t), "check with an argument: refused", r.stdout + r.stderr)
        r = run(t)
        check(r.returncode != 0 and untouched(t), "no command: refused", r.stdout + r.stderr)
    scratch(extra)

    def save_fails(t):
        write(f"{t}/calls/fail-save", "")
        r = run(t, "go")
        names = [w for w, _ in calls(t)]
        check(r.returncode != 0 and raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg") and not any(w.startswith("rtcwake") for w in names)
              and "no attempt" in r.stderr, "go: a failed save ends it before the alarm, the mark and mem", r.stdout + r.stderr + str(names))
    scratch(save_fails)

    def arm_fails(t):
        write(f"{t}/calls/fail-arm", "")
        r = run(t, "go")
        check(r.returncode != 0 and raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg") and "no attempt" in r.stderr,
              "go: an alarm that can't be armed ends it before the mark and mem", r.stdout + r.stderr)
    scratch(arm_fails)

    def mark_fails(t):
        os.makedirs(f"{t}/kmsg")
        r = run(t, "go")
        names = [w for w, _ in calls(t)]
        check(r.returncode != 0 and raw(t, "state") == "" and names[-1].startswith("rtcwake -d rtc1 -m disable"),
              "go: a mark that can't be written ends it before mem, and the alarm is switched off", r.stdout + r.stderr + str(names))
    scratch(mark_fails)

    def refused(t):
        os.remove(f"{t}/state")
        os.makedirs(f"{t}/state")
        r = run(t, "go")
        names = [w for w, _ in calls(t)]
        out = the_out(t)
        res = raw(t, f"out/{os.path.basename(out)}/result.txt") if out else ""
        check(r.returncode == 3 and "REFUSED: " in res and names[-1].startswith("rtcwake -d rtc1 -m disable")
              and len([w for w in names if w.startswith("save")]) == 2,
              "go: a write of mem that fails is REFUSED (3), saved, and the alarm switched off", r.stdout + r.stderr + str(names))
    scratch(refused)

    def second_save_fails(t):
        write(f"{t}/calls/fail-save-2", "")
        r = run(t, "go")
        names = [w for w, _ in calls(t)]
        check(r.returncode != 0 and "RAM only" in r.stderr and names[-1].startswith("rtcwake -d rtc1 -m disable"),
              "go: a failed second save is an error, and the alarm is still switched off", r.stdout + r.stderr + str(names))
    scratch(second_save_fails)

    def locked(t):
        with open(f"{t}/lock", "w") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            r = run(t, "go")
            check(r.returncode != 0 and untouched(t) and "another go" in r.stderr, "go: refuses while another go holds the lock", r.stdout + r.stderr)
    scratch(locked)


def main():
    if not shutil.which("bwrap"):
        print("no bwrap: the tests need a user namespace to be root in")
        return 1
    happy()
    preconditions()
    stops()
    print(f"{fails} failed" if fails else "all passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
