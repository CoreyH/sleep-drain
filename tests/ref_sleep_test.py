#!/usr/bin/env python3
"""ref-sleep check and go, without root, the reference kernel or a suspend.

The script runs as it stands, as uid 0 in a bubblewrap user namespace, with its paths pointed into a scratch directory
through its RS_* variables: files stand in for /sys/module/apple_s2r, /sys/power, the SEP driver's directory, rtc1 and
/dev/kmsg. dmesg, journalctl, rtcwake and sleep-drain-safe are stubs on PATH, and so is cat, which is how the script
reads sysfs: the stub answers for the kernel where a file can't (a written 1 reads back Y, a written deep reads back
"s2idle [deep]") and can be told to answer otherwise.

Each of those stubs also notes, in a second log, whether go's lock was held when it was called, by trying to take it.

The order of what "go" does is read from one log: every stub call, and every read of the enable parameter, mem_sleep
and the xART attribute, is written there with what the three files the script writes (enable, mem_sleep, state) held
at that moment. The write of mem returns at once here: a regular file takes it.

    python3 -I -B tests/ref_sleep_test.py
"""
import fcntl
import os
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.realpath(os.path.join(HERE, ".."))
TOOL = os.path.join(ROOT, "ref-sleep")
SEP_RO = "apple_sep.xart_writes=0 apple_sep.provision_keybag=0"
MAILBOX = "[    1.234567] apple-s2r: m1n1 mailbox at 0x9ffe000, 10 CPUs, CPU hotplug through m1n1\n"
BASE = MAILBOX + "[    2.000000] PM: an early line, before any attempt\n[    3.000000] apple-s2r: deep sleep stays off until enabled\n"
AFTER = ("[  100.100000] PM: suspend entry (deep)\n[  100.200000] apple-s2r: entering deep sleep\n[  100.300000] nvme nvme0: an unrelated line\n"
         "[  160.000000] apple-s2r: back\n[  160.100000] PM: suspend exit\n")
DEV = "396400000.sep"
# --upstream: the five masks, the sleep driver's lines, and what the log gains across the sleep.
TARGETS = ("sleep", "suspend", "hibernate", "hybrid-sleep", "suspend-then-hibernate")
MASKS = " ".join(f"systemd.mask={x}.target" for x in TARGETS)
UP_DEFAULT = "[    1.300000] apple-sleep 28e580000.sleep: deep sleep is the default: boot object resumes 0\n"
UP_AVAILABLE = "[    1.300000] apple-sleep 28e580000.sleep: deep sleep available, not the default: boot object resumes 3\n"
UP_NONE = "[    1.300000] apple-sleep 28e580000.sleep: no aurora,s2r-mailbox from the boot object: no deep sleep\n"
UP_BASE = "[    1.100000] PM: an early line, before any attempt\n[    1.200000] some driver: sleep is mentioned early\n"
UP_AFTER = ("[  100.100000] PM: suspend entry (deep)\n[  100.200000] apple-sleep 28e580000.sleep: entering\n[  100.300000] nvme nvme0: an unrelated line\n"
            "[  160.000000] apple-sleep 28e580000.sleep: boot object resumes 1\n[  160.100000] PM: suspend exit\n")
PMU = "rtc-apple-pmu 23d1f0000.spmi:pmu@f:rtc@1400"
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
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)
    os.chmod(path, mode)


def stub(t, name, body):
    write(os.path.join(t, "bin", name), "#!/bin/bash\n" + body, 0o755)


def setup(t, enable="N", devices=None, klog=BASE, rtc_name="rtc-apple-pmu 23d1f0000.spmi:pmu@f:rtc@1400", rtc_dev=True, rtc_wake="enabled"):
    for sub in ("bin", "calls", "run", "s2r/parameters", "sepdrv/module", "rtc1", "dev"):
        os.makedirs(os.path.join(t, sub))
    write(f"{t}/run/active", "/dev/mapper/root\n")
    write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw quiet {SEP_RO} sleepdrain.safe\n")
    write(f"{t}/s2r/parameters/enable", enable + "\n")
    write(f"{t}/mem_sleep", "[s2idle] deep\n")
    write(f"{t}/state", "")
    write(f"{t}/pm_test", "[none] core processors platform devices freezer\n")
    # The running kernel's own module tree, as depmod left it.
    write(f"{t}/modself/modules.dep", "kernel/foo.ko:\n")
    for name, val in ({DEV: b"disabled\n"} if devices is None else devices).items():
        os.makedirs(f"{t}/sepdrv/{name}/diag", exist_ok=True)
        if val is not None:
            write(f"{t}/sepdrv/{name}/diag/xart", val)
    if rtc_name is not None:
        write(f"{t}/rtc1/name", rtc_name + "\n")
        write(f"{t}/rtc1/wakealarm", "")
    if rtc_wake is not None:
        write(f"{t}/rtc1/device/power/wakeup", rtc_wake + "\n")
    if rtc_dev:
        write(f"{t}/dev/rtc1", "")
    write(f"{t}/klog-base", klog)
    write(f"{t}/klog-after", AFTER)
    c = f"{t}/calls"
    snap = f'''raw() {{ /usr/bin/cat "$1" 2> /dev/null | tr -d '\\n'; }}
ARGS="$*"
snap() {{
  # Whether go's lock is held now: a try on a descriptor of this stub's own.
  if [[ ! -e {t}/lock ]]; then echo "${{0##*/}} $ARGS nolock" >> {c}/locklog
  elif flock -n {t}/lock true; then echo "${{0##*/}} $ARGS free" >> {c}/locklog
  else echo "${{0##*/}} $ARGS held" >> {c}/locklog; fi
  echo "enable=$(raw {t}/s2r/parameters/enable) mem_sleep=$(raw {t}/mem_sleep) state=$(raw {t}/state)"
}}
'''
    # cat: the kernel's side of the three files a regular file can't play.
    stub(t, "cat", snap + f'''(($#)) || exec /usr/bin/cat
f=${{@: -1}}
case $f in
  {t}/s2r/parameters/enable)
    echo "cat enable | $(snap)" >> {c}/log
    [[ -f $f ]] || exit 1
    if [[ $(raw "$f") == 1 ]]; then [[ -e {c}/enable-ignored ]] && echo N || echo Y; else /usr/bin/cat "$f"; fi ;;
  {t}/mem_sleep)
    echo "cat mem_sleep | $(snap)" >> {c}/log
    # calls/enable-selects-deep: as the reference's driver does, a written enable changes the selection by itself.
    if [[ -e {c}/enable-selects-deep && $(raw "$f") == "[s2idle] deep" && $(raw {t}/s2r/parameters/enable) == 1 ]]; then
      echo "s2idle [deep]"; exit 0
    fi
    case $(raw "$f") in
      deep) [[ -e {c}/deep-ignored ]] && echo "[s2idle] deep" || echo "s2idle [deep]" ;;
      s2idle) [[ -e {c}/s2idle-ignored ]] && echo "s2idle [deep]" || echo "[s2idle] deep" ;;
      *) /usr/bin/cat "$f" ;;
    esac ;;
  */diag/xart)
    echo "cat xart | $(snap)" >> {c}/log
    if [[ -e {c}/xart-after-arm && -e {c}/armed ]]; then /usr/bin/cat {c}/xart-after-arm
    elif [[ -e {c}/xart-after-mem && $(raw {t}/state) == mem ]]; then /usr/bin/cat {c}/xart-after-mem
    else /usr/bin/cat "$f"; fi ;;
  *) exec /usr/bin/cat "$@" ;;
esac
''')
    log_out = f'''[[ ! -e {c}/fail-$0 ]] || true
/usr/bin/cat {t}/klog-base
[[ ! -f {t}/kmsg ]] || /usr/bin/cat {t}/kmsg
[[ $(/usr/bin/cat {t}/state 2> /dev/null) != mem ]] || /usr/bin/cat {t}/klog-after
'''
    stub(t, "dmesg", f"[[ ! -e {c}/fail-dmesg ]] || exit 1\n" + log_out)
    stub(t, "journalctl", snap + f'''if [[ $1 == --sync ]]; then echo "journalctl --sync | $(snap)" >> {c}/log; exit 0; fi
[[ -e {c}/journal-works ]] || exit 1
''' + log_out)
    stub(t, "rtcwake", snap + f'''echo "rtcwake $* | $(snap)" >> {c}/log
case " $* " in
  *" -m disable "*) rm -f {c}/armed ;;
  *) [[ ! -e {c}/fail-rtcwake ]] || exit 1; touch {c}/armed; echo "rtcwake: wakeup using $2"
     [[ ! -e {c}/mailbox-gone-after-arm ]] || rm -f {t}/mailbox-node ;;
esac
''')
    # systemctl show -p LoadState --value UNIT: what calls/loadstate says of that unit ("unit=state" lines), or
    # "masked", as in a boot whose masks took; calls/fail-systemctl fails it.
    stub(t, "systemctl", f'''[[ ! -e {c}/fail-systemctl ]] || exit 1
unit=${{@: -1}}
st=$(sed -n "s/^$unit=//p" {c}/loadstate 2> /dev/null)
echo "${{st:-masked}}"
''')
    stub(t, "save", snap + f'''echo "save $* | $(snap)" >> {c}/log
n=$(grep -c "^save " {c}/log)
# calls/hold-save: this save waits until calls/release is there (a go held in the middle, for the second go's test).
if [[ -e {c}/hold-save && $n == 1 ]]; then touch {c}/holding; while [[ ! -e {c}/release ]]; do /usr/bin/sleep 0.05; done; fi
[[ ! -e {c}/fail-save-$n ]] || {{ echo "sleep-drain-safe: couldn't write to the boot partition" >&2; exit 1; }}
echo "saved to the boot partition (sleep-drain-safe/saved/x.tar)."
''')


def run(t, *args, root=True, start=False):
    env = {"PATH": f"{t}/bin:/usr/bin", "RS_SAFE_FLAG": f"{t}/run/active", "RS_PROC_CMDLINE": f"{t}/proc-cmdline", "RS_S2R": f"{t}/s2r",
           "RS_MEM_SLEEP": f"{t}/mem_sleep", "RS_STATE": f"{t}/state", "RS_PM_TEST": f"{t}/pm_test", "RS_SEP_DRIVER": f"{t}/sepdrv",
           "RS_RTC_SYS": f"{t}/rtc1", "RS_RTC_DEV": f"{t}/dev/rtc1", "RS_KMSG": f"{t}/kmsg", "RS_SAVE": f"{t}/bin/save", "RS_LOCK": f"{t}/lock",
           "RS_MAILBOX_NODE": f"{t}/mailbox-node", "RS_RTC_CLASS": f"{t}/rtcclass", "RS_DEV": f"{t}/dev", "RS_SYSTEMCTL": f"{t}/bin/systemctl", "RS_MODULES_DIR": f"{t}/modself"}
    cmd = [TOOL, *args]
    if root:
        cmd = ["bwrap", "--unshare-user", "--uid", "0", "--gid", "0", "--dev-bind", "/", "/"] + cmd
    if start:
        return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)
    return subprocess.run(cmd, capture_output=True, text=True, env=env, timeout=60)


def events(t):
    """The log: (what, enable, mem_sleep, state) per line, the three as the files held them at that call."""
    p = f"{t}/calls/log"
    out = []
    for l in (open(p).read().splitlines() if os.path.exists(p) else []):
        what, _, s = l.partition(" | ")
        en, _, rest = s.partition(" mem_sleep=")
        ms, _, st = rest.partition(" state=")
        out.append((what, en[len("enable="):], ms, st))
    return out


def raw(t, name):
    p = f"{t}/{name}"
    return open(p).read() if os.path.isfile(p) else None


def untouched(t, enable="N\n"):
    """Nothing written: the three files as they were, no mark in the kernel log, no save, no alarm, no sync."""
    ev = [e[0] for e in events(t)]
    return (raw(t, "s2r/parameters/enable") in (enable, None) and raw(t, "mem_sleep") == "[s2idle] deep\n" and raw(t, "state") in ("", None)
            and not os.path.exists(f"{t}/kmsg") and not any(e.startswith(("save", "rtcwake", "journalctl")) for e in ev))


def flag(t, name, value=""):
    write(f"{t}/calls/{name}", value)


def happy():
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = run(t, "check")
        o = p.stdout
        check(p.returncode == 0 and o.count("\nok      ") + o.startswith("ok      ") == 6 and "NOT OK" not in o and "all of the preconditions hold" in o
              and f"this kernel's own module tree is there: {t}/modself/modules.dep" in o
              and "the kernel log has the mailbox line: " + MAILBOX.strip() in o and 'the bound driver\'s diag/xart reads "disabled"' in o
              and "write 1 to" in o and "(one way for this boot)" in o and "write deep to" in o and "sleep-drain-safe" not in o.replace(f"{t}/bin/save", "")
              and f"{t}/bin/save save" in o and "arm the wake: rtcwake -d rtc1 -m no -s SECONDS" in o and "write mem to" in o and "Nothing was changed by this check" in o
              and untouched(t),
              "check with everything in place: the six findings, each ok, and what go would do, in order; nothing written, saved, armed or marked",
              o + p.stderr + str(events(t)))
        p = run(t, "go")
        o, ev = p.stdout, events(t)
        kinds = [e[0] for e in ev]
        # 1. enable before anything else is written.
        i_en = next((i for i, e in enumerate(ev) if e[1] == "1"), None)
        ok_en = i_en is not None and ev[i_en] == ("cat enable", "1", "[s2idle] deep", "") and all(e[1:] == ("N", "[s2idle] deep", "") for e in ev[:i_en])
        check(ok_en, "go: 1 is written to enable first, with mem_sleep and state still as they were, and read back; nothing was written before it", ev)
        # 2. deep after it, read back.
        i_deep = next((i for i, e in enumerate(ev) if e[2] == "deep"), None)
        ok_deep = ok_en and i_deep is not None and i_deep > i_en and ev[i_deep] == ("cat mem_sleep", "1", "deep", "")
        check(ok_deep, "    then deep is written to mem_sleep and read back, with enable on and nothing written to state", ev)
        # 3. the save.
        saves = [i for i, k in enumerate(kinds) if k == "save save"]
        ok_save = ok_deep and len(saves) == 2 and saves[0] > i_deep and ev[saves[0]][1:] == ("1", "deep", "") and not any(k.startswith("rtcwake") for k in kinds[:saves[0]])
        check(ok_save, "    then the save (sleep-drain-safe save), before any alarm is armed and before state is written", ev)
        # 4. the wake.
        arms = [i for i, k in enumerate(kinds) if k.startswith("rtcwake") and "-m no" in k]
        ok_arm = ok_save and len(arms) == 1 and arms[0] > saves[0] and kinds[arms[0]] == "rtcwake -d rtc1 -m no -s 60" and ev[arms[0]][3] == ""
        check(ok_arm, "    then the wake: rtcwake -d rtc1 -m no -s 60 (the default), once, state still unwritten", ev)
        # 5. the xART proof once more, as the last thing before the write.
        before = [i for i, e in enumerate(ev) if e[3] == ""]
        ok_x = ok_arm and ev[before[-1]][0] == "cat xart" and before[-1] > arms[0] and before == list(range(len(before)))
        check(ok_x, "    then the xART attribute is read once more: the last thing logged before state holds mem, and nothing is logged between it and the write", ev)
        # 6. the write, and what follows it.
        after = ev[len(before):]
        ok_after = (ok_x and raw(t, "state") == "mem\n" and all(e[3] == "mem" for e in after) and [e[0] for e in after if e[0] == "cat xart"] == ["cat xart"]
                    and saves[1] >= len(before) and kinds.index("cat xart", len(before)) < saves[1])
        check(ok_after, "    then mem is written to state, once; after it the xART attribute is read again and the log saved again", ev)
        mark = raw(t, "kmsg") or ""
        check(mark.count("\n") == 1 and mark.startswith("ref-sleep: attempt ") and "mem_sleep deep, wake armed 60 s from now" in mark,
              "    the kernel log is marked once, before the write, with what the attempt is", mark)
        check(raw(t, "mem_sleep") == "s2idle\n" and "mem_sleep is back to: [s2idle] deep" in o.replace(f"{t}/", "") and raw(t, "s2r/parameters/enable") == "1\n"
              and kinds[-1] == "cat mem_sleep" and any(k == "rtcwake -d rtc1 -m disable" for k in kinds[saves[1]:]),
              "    at the end mem_sleep is put back to s2idle and read back, and the alarm switched off; enable stays on (one way)", o + str(kinds[-4:]))
        lines = o[o.index("the kernel log since the attempt"):] if "the kernel log since the attempt" in o else ""
        check(p.returncode == 0 and "the write of mem returned without an error after " in o and " s by the clock" in o
              and "PM: suspend entry (deep)" in lines and "apple-s2r: entering deep sleep" in lines and "apple-s2r: back" in lines and "PM: suspend exit" in lines
              and "an unrelated line" not in o and "an early line, before any attempt" not in lines and "deep sleep stays off until enabled" not in lines
              and "ref-sleep: attempt" not in lines and "the xART proof still holds" in lines and "saved this boot's log again" in lines,
              "    it prints the write's result and how long it took, the kernel log's lines since the mark that mention s2r, PM: or suspend (not the earlier ones,"
              " not unrelated ones), that the xART proof still holds, and that it saved again; exit 0", o + p.stderr)
    # SECONDS, and an enable that is on already.
    with tempfile.TemporaryDirectory() as t:
        setup(t, enable="Y")
        p = run(t, "go", "900")
        kinds = [e[0] for e in events(t)]
        check(p.returncode == 0 and "rtcwake -d rtc1 -m no -s 900" in kinds and raw(t, "s2r/parameters/enable") == "Y\n" and "already reads Y: not written" in p.stdout
              and raw(t, "state") == "mem\n" and "wake armed 900 s from now" in raw(t, "kmsg"),
              "go 900 with enable reading Y already: enable isn't written, the wake is armed 900 s out, the attempt is made", p.stdout + p.stderr)
    for enable in ("1",):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            write(f"{t}/s2r/parameters/enable", "1\n")
            flag(t, "enable-ignored")     # the stub then reads a raw 1 as N: an int parameter that reads 1 is what is wanted here
            os.remove(f"{t}/calls/enable-ignored")
            stub(t, "noop", "exit 0\n")
            p = run(t, "check")
            check(p.returncode == 0 and "leave apple_s2r's enable as it is (it reads Y)" in p.stdout, "check with enable on already: go would leave it", p.stdout + p.stderr)
    for bad in ("abc", "14", "0", "3601", "-5", "1e3", "60s", ""):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            p = run(t, "go", bad)
            check(p.returncode != 0 and "SECONDS is a whole number from 15 to 3600" in p.stderr and "Nothing written" in p.stderr and untouched(t) and events(t) == [],
                  f"go {bad!r}: refused before anything is read or written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        for n in ("15", "3600"):
            write(f"{t}/state", "")
            p = run(t, "go", n)
            check(p.returncode == 0 and f"rtcwake -d rtc1 -m no -s {n}" in [e[0] for e in events(t)], f"go {n}: taken", p.stdout + p.stderr)
        for args in (["go", "60", "70"], ["check", "x"], [], ["sleep"], ["go", "--force"]):
            before = len(events(t))
            p = run(t, *args)
            check(p.returncode != 0 and ("usage: ref-sleep check | go [SECONDS]" in p.stderr or "SECONDS is a whole number" in p.stderr) and len(events(t)) == before,
                  f"ref-sleep {' '.join(args)}: refused with the usage, nothing done", p.stdout + p.stderr)


def preconditions():
    def no_flag(t): os.remove(f"{t}/run/active")
    def no_word(t): write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw quiet {SEP_RO}\n")
    def word_after_sep(t): write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw quiet {SEP_RO} -- sleepdrain.safe\n")
    def word_inside(t): write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw x=sleepdrain.safe sleepdrain.safe2 {SEP_RO}\n")
    def no_module(t): os.rename(f"{t}/s2r", f"{t}/s2r.away")
    def no_mailbox(t): write(f"{t}/klog-base", "[    1.2] apple-s2r: no m1n1 mailbox, doing nothing\n[    2.0] PM: something\n")
    def no_log(t): flag(t, "fail-dmesg")
    def no_tree(t): shutil.rmtree(f"{t}/modself")
    def no_dep(t): os.remove(f"{t}/modself/modules.dep")
    cases = (("this kernel's own module tree is gone", no_tree, "this kernel's own module tree is NOT there"),
             ("this kernel's module tree has no modules.dep", no_dep, "this kernel's own module tree is NOT there"),("the safe boot's marker isn't there", no_flag, "not a safe boot"),
             ("sleepdrain.safe isn't on the kernel's command line", no_word, "sleepdrain.safe isn't on the kernel's command line"),
             ("sleepdrain.safe is on the command line only after a --", word_after_sep, "sleepdrain.safe isn't on the kernel's command line"),
             ("sleepdrain.safe is only part of other words", word_inside, "sleepdrain.safe isn't on the kernel's command line"),
             ("/sys/module/apple_s2r isn't there", no_module, "this kernel doesn't have the reference's driver"),
             ("the kernel log has no mailbox line", no_mailbox, 'the kernel log has no "apple-s2r: m1n1 mailbox at" line'),
             ("the kernel log can't be read at all", no_log, 'the kernel log has no "apple-s2r: m1n1 mailbox at" line'))
    for what, do, why in cases:
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            do(t)
            for cmd in (["check"], ["go"], ["go", "30"]):
                p = run(t, *cmd)
                o = p.stdout
                check(p.returncode != 0 and f"NOT OK  " in o and why in o and o.count("NOT OK") == 1 and o.count("\nok      ") + o.startswith("ok      ") == 5
                      and untouched(t) and "all of the preconditions hold" not in o
                      and (("would refuse and write nothing" in o) if cmd == ["check"] else ("nothing written, no suspend asked for" in p.stderr)),
                      f"{' '.join(cmd)} when {what}: that one finding NOT OK, the other five ok, and nothing written: no enable, no deep, no save, no alarm, no mem",
                      o + p.stderr + str(events(t)))
    # The xART proof: the strict reading, as sleep-drain-safe status and run-floor make it.
    DEV2 = "396500000.sep"
    xart = (("the device says enabled", {DEV: b"enabled\n"}, "reads $'enabled\\n'"),
            ("no device is bound", {}, "no device is bound to apple_sep"),
            ("the bound device has no such attribute", {DEV: None}, "diag/xart isn't there or can't be read"),
            ("the attribute is empty", {DEV: b""}, "reads '', which isn't exactly"),
            ("the attribute says disabled with no newline", {DEV: b"disabled"}, "reads disabled, which isn't exactly"),
            ("the attribute says disabled and something after it", {DEV: b"disabled\nenabled\n"}, "which isn't exactly"),
            ("the attribute says disabled and a second newline", {DEV: b"disabled\n\n"}, "which isn't exactly"),
            ("the attribute says disabled with a space", {DEV: b"disabled \n"}, "which isn't exactly"),
            ("the attribute says DISABLED", {DEV: b"DISABLED\n"}, "which isn't exactly"),
            ("the attribute says 0", {DEV: b"0\n"}, "which isn't exactly"),
            ("one of two devices says enabled", {DEV: b"disabled\n", DEV2: b"enabled\n"}, DEV2 + "'s diag/xart reads"),
            ("the first of two says enabled", {DEV: b"enabled\n", DEV2: b"disabled\n"}, DEV + "'s diag/xart reads"),
            ("one of two has no attribute", {DEV: b"disabled\n", DEV2: None}, DEV2 + "'s diag/xart isn't there"),
            ("the only thing with the attribute is the driver's link to its module", {"module": b"disabled\n"}, "no device is bound to apple_sep"))
    for what, devices, why in xart:
        with tempfile.TemporaryDirectory() as t:
            setup(t, devices=devices)
            for cmd in (["check"], ["go"]):
                p = run(t, *cmd)
                check(p.returncode != 0 and "NOT OK  the Secure Enclave's store (xART) is NOT shown read-only: " in p.stdout and why in p.stdout and p.stdout.count("NOT OK") == 1 and untouched(t),
                      f"{' '.join(cmd)} when {what}: the store is not shown read-only, and nothing is written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        os.makedirs(f"{t}/x")
        setup(f"{t}/x", devices={})
        os.rmdir(f"{t}/x/sepdrv/module")
        os.rmdir(f"{t}/x/sepdrv")
        p = run(f"{t}/x", "go")
        check(p.returncode != 0 and "no device is bound to apple_sep" in p.stdout and untouched(f"{t}/x"), "go with no apple_sep driver directory at all: refused, nothing written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t, devices={DEV: b"disabled\n", "396500000.sep": b"disabled\n"})
        p = run(t, "go")
        check(p.returncode == 0 and "for each of its 2 devices" in p.stdout and "the xART proof holds still (2 devices)" in p.stdout and raw(t, "state") == "mem\n",
              "go with two bound devices both saying disabled: taken", p.stdout + p.stderr)
    # All of them at once: every finding is printed, not only the first.
    with tempfile.TemporaryDirectory() as t:
        setup(t, devices={DEV: b"enabled\n"})
        os.remove(f"{t}/run/active")
        write(f"{t}/proc-cmdline", "root=x\n")
        os.rename(f"{t}/s2r", f"{t}/s2r.away")
        write(f"{t}/klog-base", "nothing\n")
        shutil.rmtree(f"{t}/modself")
        p = run(t, "go")
        check(p.returncode != 0 and p.stdout.count("NOT OK") == 6 and "6 of the preconditions don't hold" in p.stderr and untouched(t, enable=None),
              "go with none of the six holding: all six are said, and nothing is written", p.stdout + p.stderr)
    # The mailbox line only in the journal: the ring buffer has wrapped.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "fail-dmesg")
        flag(t, "journal-works")
        p = run(t, "check")
        check(p.returncode == 0 and "the kernel log has the mailbox line" in p.stdout, "check when dmesg gives nothing and the journal has the mailbox line: ok", p.stdout + p.stderr)
        p = run(t, "go")
        check(p.returncode == 0 and "PM: suspend entry (deep)" in p.stdout and "an early line" not in p.stdout[p.stdout.index("the kernel log since"):],
              "    and go there takes the lines since the mark from the journal", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        for cmd in (["check"], ["go"]):
            p = run(t, *cmd, root=False)
            check(p.returncode != 0 and "run as root" in p.stderr and untouched(t) and events(t) == [], f"{cmd[0]} without root: refused, nothing read or written", p.stdout + p.stderr)


def go_stops():
    """Each step of go failing: what was written before it stays said, nothing after it happens, and mem_sleep is put back."""
    def no_suspend(t):
        return raw(t, "state") == "" and "writing mem" not in open(f"{t}/out").read()

    def go(t, *args):
        p = run(t, "go", *args)
        write(f"{t}/out", p.stdout)
        return p, [e[0] for e in events(t)]

    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "enable-ignored")
        p, kinds = go(t)
        check(p.returncode != 0 and "wrote 1 to" in p.stderr and "it reads N: deep sleep is not enabled" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "[s2idle] deep\n"
              and not any(k.startswith(("save", "rtcwake")) for k in kinds) and not os.path.exists(f"{t}/kmsg"),
              "go when enable doesn't take the 1: it stops; mem_sleep is never written, nothing saved, armed, marked or suspended", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.remove(f"{t}/s2r/parameters/enable")
        p, kinds = go(t)
        check(p.returncode != 0 and "can't read" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "[s2idle] deep\n" and not any(k.startswith(("save", "rtcwake")) for k in kinds),
              "go when the enable parameter isn't there: it stops, nothing written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "deep-ignored")
        p, kinds = go(t)
        check(p.returncode != 0 and "[deep] isn't selected" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "deep\n" and kinds[-1] == "cat mem_sleep"
              and "COULD NOT" not in p.stderr and not any(k.startswith(("save", "rtcwake")) for k in kinds) and not os.path.exists(f"{t}/kmsg"),
              "go when mem_sleep doesn't select deep: it stops; the selection is read again at the end and is what it was, so nothing is written back; nothing saved,"
              " armed, marked or suspended", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(f"{t}/mem_sleep", "s2idle deep\n")
        p, kinds = go(t)
        check(p.returncode != 0 and "with nothing selected" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "s2idle deep\n" and not any(k.startswith(("save", "rtcwake")) for k in kinds),
              "go when mem_sleep shows no selection to put back later: it stops before writing deep", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "fail-save-1")
        p, kinds = go(t)
        check(p.returncode != 0 and "the save failed" in p.stderr and "No suspend asked for" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "s2idle\n"
              and "mem_sleep is back to: [s2idle] deep" in p.stdout and not any(k.startswith("rtcwake") for k in kinds) and not os.path.exists(f"{t}/kmsg") and kinds.count("save save") == 1,
              "go when the save fails: no record, no attempt; no alarm armed, nothing marked, mem never written, and mem_sleep is put back to s2idle", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "fail-rtcwake")
        p, kinds = go(t)
        check(p.returncode != 0 and "rtcwake couldn't arm rtc1" in p.stderr and no_suspend(t) and raw(t, "mem_sleep") == "s2idle\n" and not os.path.exists(f"{t}/kmsg"),
              "go when rtcwake fails on a PMU RTC that is there: it stops (a timed wake was expected); mem never written, mem_sleep put back", p.stdout + p.stderr)
    # The proof gone between the first reading and the last: the attribute changes once the alarm is armed.
    for val, why in ((b"enabled\n", "reads $'enabled\\n'"), (b"disabled", "reads disabled, which isn't exactly"), (b"", "reads ''")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            flag(t, "xart-after-arm", val)
            p, kinds = go(t)
            check(p.returncode != 0 and "the Secure Enclave's store (xART) is no longer shown read-only" in p.stderr and why in p.stderr and "No suspend asked for" in p.stderr
                  and no_suspend(t) and raw(t, "mem_sleep") == "s2idle\n" and kinds.count("rtcwake -d rtc1 -m no -s 60") == 1 and "rtcwake -d rtc1 -m disable" in kinds
                  and kinds.count("save save") == 1,
                  f"go when the xART attribute reads {val!r} at the last check, after reading disabled at the first: mem is never written; the alarm is switched off and mem_sleep put back",
                  p.stdout + p.stderr + str(kinds))
    # No timed wake: said, and the attempt goes on.
    for what, kw, why in (("/dev/rtc1 isn't there", dict(rtc_dev=False), "NO TIMED WAKE IS ARMED: rtc1 isn't there"),
                          ("rtc1 is another RTC", dict(rtc_name="rtc-macsmc macsmc-rtc"), 'NO TIMED WAKE IS ARMED: rtc1 is named "rtc-macsmc macsmc-rtc", not the PMU\'s RTC'),
                          ("rtc1 has no name", dict(rtc_name=None), "NO TIMED WAKE IS ARMED")):
        with tempfile.TemporaryDirectory() as t:
            setup(t, **kw)
            p = run(t, "check")
            check(p.returncode == 0 and "no timed wake" in p.stdout and "arm NO timed wake" in p.stdout, f"check when {what}: it says go would arm no timed wake", p.stdout + p.stderr)
            p, kinds = go(t)
            check(p.returncode == 0 and why in p.stdout and "The power button, a key or the lid are the wakes" in p.stdout and not any(k.startswith("rtcwake") for k in kinds)
                  and raw(t, "state") == "mem\n" and "no timed wake" in raw(t, "kmsg"),
                  f"go when {what}: it says no timed wake is armed and what the wakes are, calls rtcwake not at all, and makes the attempt", p.stdout + p.stderr)
    # The write refused by the kernel (here: state is a directory, so the write fails).
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.remove(f"{t}/state")
        os.makedirs(f"{t}/state")
        p = run(t, "go")
        kinds = [e[0] for e in events(t)]
        check(p.returncode != 0 and "THE WRITE OF mem FAILED after " in p.stdout and "The kernel refused or aborted the suspend" in p.stdout and "returned without an error" not in p.stdout
              and kinds.count("save save") == 2 and "the xART proof still holds" in p.stdout and open(f"{t}/mem_sleep").read() == "s2idle\n" and "rtcwake -d rtc1 -m disable" in kinds,
              "go when the write of mem fails: it says so with the error, still prints the log's lines and the xART reading, saves again, puts mem_sleep back, and exits non-zero",
              p.stdout + p.stderr)
    # After the wake: the proof gone, the second save failing, mem_sleep not going back.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "xart-after-mem", b"enabled\n")
        p, kinds = go(t)
        check(p.returncode != 0 and "THE xART PROOF NO LONGER HOLDS" in p.stdout and "reads $'enabled\\n'" in p.stdout and kinds.count("save save") == 2 and raw(t, "state") == "mem\n",
              "go when the xART attribute reads enabled after the wake: said in capitals, saved all the same, exit non-zero", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "fail-save-2")
        p, kinds = go(t)
        check(p.returncode != 0 and "the save after the attempt failed" in p.stderr and "saved this boot's log again" not in p.stdout and raw(t, "mem_sleep") == "s2idle\n",
              "go when the save after the attempt fails: said, exit non-zero, mem_sleep still put back", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "s2idle-ignored")
        p, kinds = go(t)
        check(p.returncode != 0 and "COULD NOT put" in p.stderr and "restart before closing the lid" in p.stderr,
              "go when mem_sleep doesn't go back to s2idle afterwards: said in capitals with what to do, exit non-zero", p.stdout + p.stderr)
    # The mark can't be written: the attempt goes on, and the lines are the last that match.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.makedirs(f"{t}/kmsg")
        p, kinds = go(t)
        check(p.returncode == 0 and "couldn't mark the kernel log" in p.stderr and "the mark isn't in the kernel log" in p.stdout and "PM: suspend exit" in p.stdout and raw(t, "state") == "mem\n",
              "go when the kernel log can't be marked: said; the attempt is made, and the last matching lines are shown as such", p.stdout + p.stderr)
    # pm_test set: a note, in both commands.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        write(f"{t}/pm_test", "none core processors platform [devices] freezer\n")
        for cmd in ("check", "go"):
            p = run(t, cmd)
            check("NOTE:" in p.stdout and "pm_test reads: none core processors platform [devices] freezer" in p.stdout and "not a real one" in p.stdout,
                  f"{cmd} with pm_test set to devices: a note that the suspend would be the kernel's test of one", p.stdout + p.stderr)


def one_at_a_time():
    """Pullfrog on #136: two go's at once would each put back the other's mem_sleep and switch off the other's alarm."""
    def locklog(t):
        p = f"{t}/calls/locklog"
        return open(p).read().splitlines() if os.path.exists(p) else []

    # The lock held by somebody else: go ends at once, with nothing read of the sleep state and nothing written.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        with open(f"{t}/lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            p = run(t, "go")
            check(p.returncode != 0 and "another ref-sleep go is running" in p.stderr and "wrote nothing and asked for no suspend" in p.stderr and untouched(t)
                  and events(t) == [] and p.stdout == "",
                  "go while another holds the lock: it ends at once; nothing read, nothing written, no save, no alarm, no suspend", p.stdout + p.stderr)
            p = run(t, "check")
            check(p.returncode == 0 and "all of the preconditions hold" in p.stdout and untouched(t), "    check meanwhile: it changes nothing, and needs no lock", p.stdout + p.stderr)
        p = run(t, "go")
        check(p.returncode == 0 and raw(t, "state") == "mem\n", "    go once the lock is free: the attempt is made", p.stdout + p.stderr)
    # The lock is held from before the first reading to the end of the putting-back: every stub call of a go finds it held.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = run(t, "go")
        ll = locklog(t)
        check(p.returncode == 0 and len(ll) >= 12 and all(l.endswith(" held") for l in ll) and ll[-1].startswith("cat ") and any(l.startswith("rtcwake -d rtc1 -m disable") for l in ll[-3:])
              and any("cat" in l and "xart" in l for l in ll[:2]),
              "go: the lock is held at every step, from the first reading of the preconditions to the last of the EXIT trap (the alarm switched off, mem_sleep put back and read)",
              "\n".join(ll))
        with open(f"{t}/lock", "w") as f:
            got = True
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                got = False
        check(got, "    and it is free again once go has ended")
    # And when go stops early: still held through the putting-back.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "xart-after-arm", b"enabled\n")
        p = run(t, "go")
        ll = locklog(t)
        check(p.returncode != 0 and all(l.endswith(" held") for l in ll) and ll[-1].startswith("cat ") and raw(t, "mem_sleep") == "s2idle\n",
              "go that stops at the last xART check: the lock is held until mem_sleep is put back", "\n".join(ll))
    # Two at once: the first is held in the middle of its save, with deep selected and nothing armed yet.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "hold-save")
        first = run(t, "go", "30", start=True)
        deadline = time.time() + 30
        while not os.path.exists(f"{t}/calls/holding") and time.time() < deadline:
            time.sleep(0.05)
        mid = raw(t, "mem_sleep")
        n = len(events(t))
        second = run(t, "go", "40")
        same = len(events(t)) == n and raw(t, "mem_sleep") == mid == "deep\n" and raw(t, "state") == ""
        flag(t, "release")
        out, err = first.communicate(timeout=60)
        kinds = [e[0] for e in events(t)]
        check(os.path.exists(f"{t}/calls/holding") and second.returncode != 0 and "another ref-sleep go is running" in second.stderr and second.stdout == "" and same,
              "a second go while the first is in the middle (deep selected, its save running): the second ends at once and touches nothing: mem_sleep still deep, no call of its own",
              second.stdout + second.stderr)
        check(first.returncode == 0 and raw(t, "mem_sleep") == "s2idle\n" and raw(t, "state") == "mem\n" and kinds.count("rtcwake -d rtc1 -m no -s 30") == 1
              and not any("-s 40" in k for k in kinds) and kinds.count("rtcwake -d rtc1 -m disable") == 1 and "mem_sleep is back to: [s2idle] deep" in out.replace(f"{t}/", ""),
              "    the first then finishes as if alone: its own alarm armed once and switched off once, and mem_sleep back to s2idle, the selection from before either of them",
              out + err + str(kinds))
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        os.makedirs(f"{t}/lock")
        p = run(t, "go")
        check(p.returncode != 0 and "couldn't open the lock" in p.stderr and untouched(t) and events(t) == [], "go when the lock can't be opened: refused, nothing written", p.stdout + p.stderr)


def wake_source():
    """The reference mode's rtc1 (Pullfrog on #138): named as the PMU's and not a wake source, it is not armed. That mode
    says so and goes on, as it does when rtc1 isn't the PMU's at all."""
    for what, wake, reads in (("its device/power/wakeup reads disabled", "disabled", "reads disabled"), ("it has no device/power/wakeup", None, "reads nothing: there is no such file")):
        with tempfile.TemporaryDirectory() as t:
            setup(t, rtc_wake=wake)
            why = f"is not enabled as a wake source (its device/power/wakeup {reads})"
            p = run(t, "check")
            check(p.returncode == 0 and "no timed wake: rtc1 is named" in p.stdout and why in p.stdout and "arm NO timed wake" in p.stdout and untouched(t),
                  f"check when rtc1 is the PMU's RTC and {what}: it says no timed wake, and why", p.stdout + p.stderr)
            p = run(t, "go")
            kinds = [e[0] for e in events(t)]
            check(p.returncode == 0 and "4. NO TIMED WAKE IS ARMED: rtc1 is named" in p.stdout and why in p.stdout and "it would wake nothing" in p.stdout
                  and "The power button, a key or the lid are the wakes" in p.stdout and not any(k.startswith("rtcwake") for k in kinds)
                  and raw(t, "state") == "mem\n" and "no timed wake" in raw(t, "kmsg"),
                  f"go when {what}: no alarm is set on an RTC that wakes nothing; it says so and what the wakes are, and makes the attempt", p.stdout + p.stderr)


def selection_before():
    """Pullfrog on #137, from the first go on the real boot: enabling the reference's driver selects deep by itself, so the
    selection to put back has to be read before the enable."""
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "enable-selects-deep")
        p = run(t, "go")
        ev = events(t)
        kinds = [e[0] for e in ev]
        first_enable = next(i for i, e in enumerate(ev) if e[1] == "1")
        check(p.returncode == 0 and raw(t, "mem_sleep") == "s2idle\n" and "mem_sleep is back to: [s2idle] deep" in p.stdout.replace(f"{t}/", "")
              and any(e[0] == "cat mem_sleep" for e in ev[:first_enable]) and "rtcwake -d rtc1 -m disable" in kinds and raw(t, "state") == "mem\n",
              "go with a driver whose enable selects deep by itself: mem_sleep is read before the enable is written, and afterwards it is put back to s2idle, the"
              " selection from before, not to the deep the enable made", p.stdout + p.stderr + str(ev[:first_enable + 2]))
    # The same driver, and the run stops after the enable: the selection the enable changed is put back all the same.
    for what, name in (("the save fails", "fail-save-1"), ("the alarm can't be armed", "fail-rtcwake"), ("the store reads enabled at the last check", "xart-after-arm")):
        with tempfile.TemporaryDirectory() as t:
            setup(t)
            flag(t, "enable-selects-deep")
            flag(t, name, b"enabled\n" if name == "xart-after-arm" else "")
            p = run(t, "go")
            check(p.returncode != 0 and raw(t, "state") == "" and raw(t, "mem_sleep") == "s2idle\n" and "mem_sleep is back to: [s2idle] deep" in p.stdout.replace(f"{t}/", ""),
                  f"go with that driver when {what}: no suspend, and mem_sleep is put back to s2idle, not left at the deep the enable selected", p.stdout + p.stderr)
    # An enable that doesn't take, with that driver or not: nothing changed the selection, and nothing is written to it.
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        flag(t, "enable-ignored")
        p = run(t, "go")
        check(p.returncode != 0 and raw(t, "mem_sleep") == "[s2idle] deep\n" and "is back to" not in p.stdout and "COULD NOT" not in p.stderr,
              "go when the enable doesn't take: the selection is what it was, and mem_sleep isn't written at all", p.stdout + p.stderr)
    # deep selected before the run wrote anything: that is what was there, it says so, and it stays.
    with tempfile.TemporaryDirectory() as t:
        setup(t, enable="Y")
        write(f"{t}/mem_sleep", "s2idle [deep]\n")
        p = run(t, "go")
        check(p.returncode == 0 and "0. NOTE: " in p.stdout and "has deep selected already, before this run wrote anything" in p.stdout
              and "a lid close is then a deep sleep with no wake armed" in p.stdout and raw(t, "state") == "mem\n",
              "go with deep selected before it wrote anything: it says so, and that deep is what stays afterwards", p.stdout + p.stderr)


def up_setup(t, default=True, devices=None, klog=None, cmdline=None, rtcs=None, mailbox=True):
    """The upstream kernel's boot: no apple_s2r module, the sleep targets masked, the loader's mailbox in the device tree,
    the sleep driver's line in the log, deep offered (and selected, if it is the default), and the RTCs by name."""
    setup(t, devices=devices, klog=UP_BASE + (UP_DEFAULT if default else UP_AVAILABLE) if klog is None else klog)
    shutil.rmtree(f"{t}/s2r")
    write(f"{t}/proc-cmdline", (f"root=UUID=aaaa rw quiet {MASKS} sleepdrain.safe" if cmdline is None else cmdline) + "\n")
    write(f"{t}/mem_sleep", "s2idle [deep]\n" if default else "[s2idle] deep\n")
    write(f"{t}/klog-after", UP_AFTER)
    if mailbox:
        write(f"{t}/mailbox-node", b"\x00\x00\x00\x08")
    for name, spec in ({"rtc0": ("rtc-macsmc macsmc-rtc", True), "rtc1": (PMU, True)} if rtcs is None else rtcs).items():
        # (its name, whether /dev has it, what its device/power/wakeup reads: "enabled" if not said, None for no such file)
        label, dev, wake = (tuple(spec) + ("enabled",))[:3]
        write(f"{t}/rtcclass/{name}/name", label + "\n")
        write(f"{t}/rtcclass/{name}/wakealarm", "")
        if wake is not None:
            write(f"{t}/rtcclass/{name}/device/power/wakeup", wake + "\n")
        if dev and not os.path.exists(f"{t}/dev/{name}"):
            write(f"{t}/dev/{name}", "")
        if not dev and os.path.exists(f"{t}/dev/{name}"):
            os.remove(f"{t}/dev/{name}")
    os.makedirs(f"{t}/rtcclass", exist_ok=True)


def up_untouched(t, mem="s2idle [deep]\n"):
    ev = [e[0] for e in events(t)]
    return (raw(t, "mem_sleep") == mem and raw(t, "state") in ("", None) and not os.path.exists(f"{t}/kmsg")
            and not any(e.startswith(("save", "rtcwake", "journalctl")) for e in ev))


def oks(o):
    return o.count("\nok      ") + o.startswith("ok      ")


def upstream_happy():
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        p = run(t, "--upstream", "check")
        o = p.stdout
        check(p.returncode == 0 and oks(o) == 10 and "NOT OK" not in o and "OPEN" not in o and "all of the preconditions hold" in o
              and "this kernel's own module tree is there" in o and "the Secure Enclave's driver is bound: a device is bound to apple_sep" in o
              and "systemd's five sleep targets are masked on the kernel's command line" in o and "systemd shows each of the five as LoadState=masked: the masks are in effect" in o
              and "enabled as a wake source" in o and "the boot loader's mailbox is in the device tree" in o
              and "the kernel log has the sleep driver's line: " + UP_DEFAULT.strip() in o and "offers deep: s2idle [deep]" in o
              and 'the timed wake can be armed on rtc1, named "' + PMU + '"' in o and "leave" in o and "(deep is selected)" in o
              and "arm the wake: rtcwake -d rtc1 -m no -s SECONDS" in o and "--xart-writable-ok" not in o and up_untouched(t),
              "--upstream check with everything in place: the nine findings ok, the store reported read-only, the PMU's RTC found by name, what go would do; nothing changed",
              o + p.stderr)
        p = run(t, "--upstream", "go")
        o, ev = p.stdout, events(t)
        kinds = [e[0] for e in ev]
        saves = [i for i, k in enumerate(kinds) if k == "save save"]
        arms = [i for i, k in enumerate(kinds) if k.startswith("rtcwake") and "-m no" in k]
        before = [i for i, e in enumerate(ev) if e[3] == ""]
        check(p.returncode == 0 and len(saves) == 2 and len(arms) == 1 and saves[0] < arms[0] < len(before) <= saves[1] and before == list(range(len(before)))
              and kinds[arms[0]] == "rtcwake -d rtc1 -m no -s 60" and all(e[2] == "s2idle [deep]" for e in ev) and raw(t, "state") == "mem\n",
              "--upstream go with deep the default: mem_sleep is never written; the save, then the alarm on the RTC found by name (rtcwake -d rtc1 -m no -s 60), then"
              " mem to state; the second save after it", str(ev))
        mark = raw(t, "kmsg") or ""
        check(mark.count("\n") == 1 and "upstream driver, mem_sleep deep, wake armed 60 s from now on rtc1" in mark and "xART writable" not in mark
              and ev[len(before) - 1][0] == "cat xart" and "4. the mailbox node is there still, and the store reads read-only still" in o,
              "    the kernel log is marked once; the last thing before the write is the look at the mailbox node and the store", mark + str(ev))
        lines = o[o.index("the kernel log since the attempt"):] if "the kernel log since the attempt" in o else ""
        check("the write of mem returned without an error after " in o and "PM: suspend entry (deep)" in lines and "apple-sleep 28e580000.sleep: entering" in lines
              and "boot object resumes 1" in lines and "PM: suspend exit" in lines and "an unrelated line" not in o and "an early line" not in lines
              and "sleep is mentioned early" not in lines and "ref-sleep: attempt" not in lines
              and "the boot object's resume count: 0 by the driver's line at its probe, 1 by a line since the attempt" in o and "saved this boot's log again" in o,
              "    afterwards: the write's result and duration, the log's lines since the mark that mention sleep, the boot object, PM: or suspend, the resume count"
              " from before and after, the second save", o + p.stderr)
        check(raw(t, "mem_sleep") == "s2idle [deep]\n" and "mem_sleep is left as it is: s2idle [deep]" in o.replace(f"{t}/", "") and "is back to" not in o
              and kinds.count("rtcwake -d rtc1 -m disable") == 1 and not os.path.exists(f"{t}/s2r"),
              "    mem_sleep is left as it is afterwards, and said to be; the alarm is switched off; nothing of the reference's driver is touched", o + str(kinds[-4:]))
    # Not the default: deep is selected by go, read back, and stays.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, default=False)
        p = run(t, "--upstream", "check")
        check(p.returncode == 0 and "write deep to" in p.stdout and UP_AVAILABLE.strip() in p.stdout and up_untouched(t, "[s2idle] deep\n"),
              "--upstream check where deep is available and not the default: go would select it", p.stdout + p.stderr)
        p = run(t, "--upstream", "go", "30")
        ev = events(t)
        i_deep = next((i for i, e in enumerate(ev) if e[2] == "deep"), None)
        saves = [i for i, e in enumerate(ev) if e[0] == "save save"]
        check(p.returncode == 0 and i_deep is not None and ev[i_deep][0] == "cat mem_sleep" and i_deep < saves[0] and raw(t, "mem_sleep") == "deep\n"
              and "1. wrote deep to" in p.stdout and "the boot object's resume count: 3 by the driver's line at its probe, 1 by a line since the attempt" in p.stdout
              and "rtcwake -d rtc1 -m no -s 30" in [e[0] for e in ev],
              "--upstream go 30 there: deep is written and read back before the save, and is still the selection afterwards (not put back)", p.stdout + p.stderr + str(ev))
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, default=False)
        flag(t, "deep-ignored")
        p = run(t, "--upstream", "go")
        kinds = [e[0] for e in events(t)]
        check(p.returncode != 0 and "[deep] isn't selected" in p.stderr and raw(t, "state") == "" and not any(k.startswith(("save", "rtcwake")) for k in kinds),
              "--upstream go when mem_sleep doesn't take deep: it stops; nothing saved, armed or suspended", p.stdout + p.stderr)
    # No later line gives the count.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        write(f"{t}/klog-after", "[  100.1] PM: suspend entry (deep)\n[  160.1] PM: suspend exit\n")
        p = run(t, "--upstream", "go")
        check(p.returncode == 0 and "the boot object's resume count: 0 by the driver's line at its probe; no line since the attempt gives it" in p.stdout,
              "--upstream go when no line since the attempt gives the resume count: said", p.stdout + p.stderr)


def upstream_preconditions():
    def no_flag(t): os.remove(f"{t}/run/active")
    def no_word(t): write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw quiet {MASKS}\n")
    def no_node(t): os.remove(f"{t}/mailbox-node")
    def no_line(t): write(f"{t}/klog-base", UP_BASE)
    def none_line(t): write(f"{t}/klog-base", UP_BASE + UP_NONE)
    def both_lines(t): write(f"{t}/klog-base", UP_BASE + UP_DEFAULT + UP_NONE)
    def ref_line(t): write(f"{t}/klog-base", BASE)
    def no_deep(t): write(f"{t}/mem_sleep", "[s2idle]\n")
    def deeper(t): write(f"{t}/mem_sleep", "[s2idle] deeper\n")
    def no_tree(t): shutil.rmtree(f"{t}/modself")
    def no_dep(t): os.remove(f"{t}/modself/modules.dep")
    def unbound(t): shutil.rmtree(f"{t}/sepdrv/{DEV}")
    def no_driver(t): shutil.rmtree(f"{t}/sepdrv")
    # The Mac's own case (four runs made that way): the test kernel's module tree moved away since its install, so no
    # apple_sep; --xart-writable-ok, given in the third command of each case, covered "no device bound" before.
    cases = [("this kernel's own module tree is gone", no_tree, "this kernel's own module tree is NOT there"),
             ("this kernel's module tree has no modules.dep", no_dep, "this kernel's own module tree is NOT there"),
             ("no device is bound to apple_sep", unbound, "no device is bound to apple_sep"),
             ("there is no apple_sep driver at all", no_driver, "no device is bound to apple_sep"),("the safe boot's marker isn't there", no_flag, "not a safe boot"),
             ("sleepdrain.safe isn't on the kernel's command line", no_word, "sleepdrain.safe isn't on the kernel's command line"),
             ("the mailbox node isn't in the device tree", no_node, "the boot loader gave this kernel no mailbox"),
             ("the kernel log has no line of the sleep driver", no_line, 'the kernel log has no "deep sleep ...: boot object resumes N" line'),
             ("the kernel log has the driver's no-mailbox line", none_line, 'the kernel log has the sleep driver\'s "no deep sleep" line'),
             ("the kernel log has both the driver's line and its no-mailbox line", both_lines, 'the kernel log has the sleep driver\'s "no deep sleep" line'),
             ("the kernel log has the reference driver's mailbox line and not this driver's", ref_line, 'the kernel log has no "deep sleep ...: boot object resumes N" line'),
             ("mem_sleep doesn't offer deep", no_deep, "doesn't offer deep: [s2idle]"),
             ("mem_sleep offers only something that starts like deep", deeper, "doesn't offer deep")]
    for x in TARGETS:
        line = f"root=UUID=aaaa rw quiet {MASKS.replace(f'systemd.mask={x}.target', '').replace('  ', ' ')} sleepdrain.safe"
        cases.append((f"the mask of {x}.target isn't on the command line", lambda t, line=line: write(f"{t}/proc-cmdline", line + "\n"),
                      f"systemd's sleep targets are not all masked on the kernel's command line (not: {x}.target)"))
    cases += [("no mask is on the command line", lambda t: write(f"{t}/proc-cmdline", "root=UUID=aaaa rw quiet sleepdrain.safe\n"),
               "(not: sleep.target suspend.target hibernate.target hybrid-sleep.target suspend-then-hibernate.target)"),
              ("the masks are on the command line only after a --", lambda t: write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw sleepdrain.safe -- {MASKS}\n"),
               "systemd's sleep targets are not all masked"),
              ("a word only looks like one of the masks", lambda t: write(f"{t}/proc-cmdline", f"root=UUID=aaaa rw {MASKS}x sleepdrain.safe\n"),
               "(not: suspend-then-hibernate.target)")]
    # In effect, not only asked for (Pullfrog on #138): the five words are on the command line in each of these, and
    # systemd doesn't show the targets as masked.
    for x in TARGETS:
        cases.append((f"the words are all there and systemd shows {x}.target as loaded", lambda t, x=x: flag(t, "loadstate", f"{x}.target=loaded\n"),
                      f"systemd doesn't show the five sleep targets as masked ({x}.target is loaded)"))
    cases += [("the words are all there and systemd shows none of the five as masked (its debug generator off)",
               lambda t: flag(t, "loadstate", "".join(f"{x}.target=loaded\n" for x in TARGETS)),
               "(sleep.target is loaded, suspend.target is loaded, hibernate.target is loaded, hybrid-sleep.target is loaded, suspend-then-hibernate.target is loaded): whatever the command line asks, the masks are not in effect"),
              ("the words are all there and systemd shows one target as not-found", lambda t: flag(t, "loadstate", "hibernate.target=not-found\n"), "(hibernate.target is not-found)"),
              ("the words are all there and systemctl fails", lambda t: flag(t, "fail-systemctl"), "sleep.target is not shown by systemctl, ")]
    for what, do, why in cases:
        with tempfile.TemporaryDirectory() as t:
            up_setup(t)
            do(t)
            mem = raw(t, "mem_sleep")
            for cmd in (["--upstream", "check"], ["--upstream", "go"], ["--upstream", "go", "--xart-writable-ok", "--no-timed-wake"]):
                p = run(t, *cmd)
                o = p.stdout
                check(p.returncode != 0 and "NOT OK  " in o and why in o and o.count("NOT OK") == 1 and oks(o) == (8 if "no device is bound" in why else 9) and up_untouched(t, mem) and "all of the preconditions hold" not in o
                      and (("would refuse and write nothing" in o) if cmd[1] == "check" else ("nothing written, no suspend asked for" in p.stderr)),
                      f"{' '.join(cmd)} when {what}: that finding NOT OK, the others ok, nothing written, whatever options are given", o + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, mailbox=False, cmdline="root=x", klog=UP_BASE)
        os.remove(f"{t}/run/active")
        write(f"{t}/mem_sleep", "[s2idle]\n")
        flag(t, "loadstate", "".join(f"{x}.target=loaded\n" for x in TARGETS))
        shutil.rmtree(f"{t}/modself")
        shutil.rmtree(f"{t}/sepdrv")
        p = run(t, "--upstream", "go", "--xart-writable-ok", "--no-timed-wake")
        check(p.returncode != 0 and p.stdout.count("NOT OK") == 9 and "9 of the preconditions don't hold" in p.stderr and up_untouched(t, "[s2idle]\n"),
              "--upstream go with none of the nine holding, and both options given: all nine are said, nothing written", p.stdout + p.stderr)
    # The words missing and the targets masked all the same: the boot's own guard wasn't there, and that is still NOT OK.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, cmdline="root=UUID=aaaa rw quiet sleepdrain.safe")
        p = run(t, "--upstream", "go")
        check(p.returncode != 0 and p.stdout.count("NOT OK") == 1 and "not all masked on the kernel's command line" in p.stdout
              and "ok      systemd shows each of the five as LoadState=masked" in p.stdout and up_untouched(t),
              "--upstream go when systemd shows the five masked and the command line doesn't ask for it: the entry's own guard is still required", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "fail-dmesg")
        flag(t, "journal-works")
        p = run(t, "--upstream", "go")
        check(p.returncode == 0 and "the kernel log has the sleep driver's line" in p.stdout and "boot object resumes 1" in p.stdout,
              "--upstream go when only the journal has the kernel log: the driver's line and the lines since the mark come from it", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        for cmd in (["--upstream", "check"], ["--upstream", "go"]):
            p = run(t, *cmd, root=False)
            check(p.returncode != 0 and "run as root" in p.stderr and up_untouched(t) and events(t) == [], f"{' '.join(cmd)} without root: refused", p.stdout + p.stderr)
        for args in (["--upstream"], ["--upstream", "sleep"], ["--upstream", "check", "x"], ["--upstream", "go", "60", "70"], ["--upstream", "go", "--force"],
                     ["--upstream", "go", "--rtc"], ["go", "--upstream"], ["check", "--upstream"]):
            p = run(t, *args)
            check(p.returncode != 0 and ("ref-sleep --upstream check | --upstream go [SECONDS] [--xart-writable-ok] [--no-timed-wake] [--rtc rtcN]" in p.stderr
                                         or (args[0] == "go" and "SECONDS is a whole number" in p.stderr))
                  and up_untouched(t) and events(t) == [], f"ref-sleep {' '.join(args)}: refused with the usage (or, after the reference's go, as a SECONDS that isn't one), nothing done",
                  p.stdout + p.stderr)
        for bad in ("abc", "14", "3601", "-5"):
            p = run(t, "--upstream", "go", bad)
            check(p.returncode != 0 and up_untouched(t) and events(t) == [], f"--upstream go {bad!r}: refused before anything is read", p.stdout + p.stderr)
        for bad in ("rtc", "1", "/dev/rtc1", "rtc1/../x", "rtc 1", ""):
            p = run(t, "--upstream", "go", "--rtc", bad)
            check(p.returncode != 0 and ("--rtc takes an RTC's name" in p.stderr or "usage" in p.stderr) and up_untouched(t) and events(t) == [],
                  f"--upstream go --rtc {bad!r}: refused before anything is read", p.stdout + p.stderr)
        p = run(t, "--upstream", "go", "--no-timed-wake", "--rtc", "rtc1")
        check(p.returncode != 0 and "--no-timed-wake and --rtc together" in p.stderr and up_untouched(t) and events(t) == [], "--upstream go --no-timed-wake --rtc rtc1: refused, they contradict", p.stderr)
        with open(f"{t}/lock", "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX)
            p = run(t, "--upstream", "go")
            check(p.returncode != 0 and "another ref-sleep go is running" in p.stderr and up_untouched(t) and events(t) == [],
                  "--upstream go while the lock is held (the same lock as the reference's go): it ends at once, nothing read or written", p.stdout + p.stderr)


def upstream_store():
    """The enclave's store with a kernel that has no read-only switch: always reported, and go on a store not shown
    read-only only with the owner's decision stated."""
    MEANS = "--xart-writable-ok stands for the owner's decision that test boots of this kernel run with the Secure Enclave's store writable, as every regular boot of this Mac does"
    states = (("the device says enabled", {DEV: b"enabled\n"}, "reads $'enabled\\n'"),
              ("the bound device has no such attribute, as with a driver that has no diag/xart", {DEV: None}, "diag/xart isn't there or can't be read"),
              ("the attribute says disabled with no newline", {DEV: b"disabled"}, "which isn't exactly"),
              ("one of two devices says enabled", {DEV: b"disabled\n", "396500000.sep": b"enabled\n"}, "396500000.sep's diag/xart reads"))
    for what, devices, why in states:
        with tempfile.TemporaryDirectory() as t:
            up_setup(t, devices=devices)
            p = run(t, "--upstream", "check")
            o = p.stdout
            check(p.returncode == 0 and "OPEN    the Secure Enclave's store (xART) is NOT shown read-only: " in o and why in o and "It is taken to be writable" in o
                  and oks(o) == 9 and "NOT OK" not in o and "so go needs --xart-writable-ok. " + MEANS in o and "It is a decision, not a check" in o and up_untouched(t),
                  f"--upstream check when {what}: reported as open, not as a failed precondition; it says go needs --xart-writable-ok and what that stands for", o + p.stderr)
            p = run(t, "--upstream", "go")
            check(p.returncode != 0 and "is not shown read-only" in p.stderr and "--xart-writable-ok wasn't given: nothing written, no suspend asked for" in p.stderr
                  and MEANS in p.stderr and "because this kernel's apple_sep has no switch for a read-only store" in p.stderr and "It is a decision, not a check" in p.stderr
                  and up_untouched(t),
                  f"--upstream go when {what}, without the option: refused with nothing written, saying what the option stands for", p.stdout + p.stderr)
            p = run(t, "--upstream", "go", "--xart-writable-ok")
            mark = raw(t, "kmsg") or ""
            check(p.returncode == 0 and "--xart-writable-ok: this attempt is made with the Secure Enclave's store WRITABLE, by the owner's decision" in p.stdout
                  and raw(t, "state") == "mem\n" and "xART writable (--xart-writable-ok)" in mark and "4. the mailbox node is there still\n" in p.stdout,
                  f"--upstream go --xart-writable-ok when {what}: it says the store is writable, marks the kernel log with it, and goes on", p.stdout + p.stderr)
    # No bound driver is not a writable store: its own finding, which the option doesn't cover.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, devices={})
        p = run(t, "--upstream", "check")
        o = p.stdout
        check(p.returncode != 0 and "NOT OK  no device is bound to apple_sep" in o and "--xart-writable-ok doesn't cover this" in o and "OPEN" not in o
              and "----    the Secure Enclave's store (xART): nothing says how it is open, with no driver bound" in o and "so go needs --xart-writable-ok" not in o and up_untouched(t),
              "--upstream check with no device bound to apple_sep: a failed precondition of its own, not a store reported as open; the option isn't offered for it", o + p.stderr)
        for args in ((), ("--xart-writable-ok",), ("--xart-writable-ok", "--no-timed-wake")):
            p = run(t, "--upstream", "go", *args)
            check(p.returncode != 0 and "NOT OK  no device is bound to apple_sep" in p.stdout and "1 of the preconditions don't hold" in p.stderr and "WRITABLE" not in p.stdout
                  and up_untouched(t), f"--upstream go {' '.join(args)} with no device bound to apple_sep: refused, nothing written; --xart-writable-ok doesn't let it pass",
                  p.stdout + p.stderr)
    # The driver gone between the start and the last look, with the option given.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, devices={DEV: b"enabled\n"})
        stub(t, "rtcwake", open(f"{t}/bin/rtcwake").read().split("\n", 1)[1] + f"case \" $* \" in *\" -m no \"*) rm -rf {t}/sepdrv/{DEV} ;; esac\n")
        p = run(t, "--upstream", "go", "--xart-writable-ok")
        check(p.returncode != 0 and "no device is bound to apple_sep any more. No suspend asked for" in p.stderr and raw(t, "state") == "",
              "--upstream go --xart-writable-ok when the driver's device is gone at the last look: no suspend", p.stdout + p.stderr)
    # Shown read-only at the start and not at the last look.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "xart-after-arm", b"enabled\n")
        p = run(t, "--upstream", "go")
        kinds = [e[0] for e in events(t)]
        check(p.returncode != 0 and "is no longer shown read-only" in p.stderr and "No suspend asked for (--xart-writable-ok wasn't given)" in p.stderr and raw(t, "state") == ""
              and "rtcwake -d rtc1 -m disable" in kinds,
              "--upstream go when the store reads read-only at the start and enabled at the last look, without the option: no suspend; the alarm switched off", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "xart-after-arm", b"enabled\n")
        p = run(t, "--upstream", "go", "--xart-writable-ok")
        check(p.returncode == 0 and "THE STORE IS NO LONGER SHOWN READ-ONLY" in p.stdout and "which --xart-writable-ok covers" in p.stdout and raw(t, "state") == "mem\n",
              "    the same with the option: said in capitals, and the attempt is made", p.stdout + p.stderr)
    # The option where the store is shown read-only: nothing changes.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        p = run(t, "--upstream", "go", "--xart-writable-ok")
        check(p.returncode == 0 and "WRITABLE" not in p.stdout and "xART writable" not in (raw(t, "kmsg") or ""),
              "--upstream go --xart-writable-ok with the store shown read-only: it isn't called writable", p.stdout + p.stderr)


def upstream_wake():
    """The alarm's RTC is the one named as the PMU's, whatever its number; with none, or several, go needs to be told."""
    SMC = "rtc-macsmc macsmc-rtc"
    cases = (("the PMU's RTC is rtc0", {"rtc0": (PMU, True), "rtc1": (SMC, True)}, "rtc0"),
             ("the PMU's RTC is rtc2", {"rtc0": (SMC, True), "rtc1": ("rtc-other", True), "rtc2": ("apple-PMU-rtc", True)}, "rtc2"),
             ("two RTCs are named as the PMU's and only one has a device node", {"rtc0": (PMU, False), "rtc1": (PMU, True)}, "rtc1"))
    for what, rtcs, want in cases:
        with tempfile.TemporaryDirectory() as t:
            up_setup(t, rtcs=rtcs)
            p = run(t, "--upstream", "go", "45")
            kinds = [e[0] for e in events(t)]
            check(p.returncode == 0 and f"rtcwake -d {want} -m no -s 45" in kinds and f"rtcwake -d {want} -m disable" in kinds and sum(k.startswith("rtcwake") for k in kinds) == 2
                  and f"wake armed 45 s from now on {want}" in raw(t, "kmsg"),
                  f"--upstream go when {what}: the alarm is armed, and switched off, on {want}", p.stdout + p.stderr + str(kinds))
    none = (("no RTC is named as the PMU's", {"rtc0": (SMC, True), "rtc1": ("rtc-other", True)}, 'no RTC has "pmu" in its name'),
            ("there is no RTC at all", {}, 'no RTC has "pmu" in its name'),
            ("the PMU's RTC has no device node", {"rtc0": (SMC, True), "rtc1": (PMU, False)}, 'no RTC has "pmu" in its name'),
            ("two RTCs are named as the PMU's", {"rtc0": (SMC, True), "rtc1": (PMU, True), "rtc2": ("apple-pmu-rtc", True)}, 'more than one RTC has "pmu" in its name (rtc1 rtc2'))
    for what, rtcs, why in none:
        with tempfile.TemporaryDirectory() as t:
            up_setup(t, rtcs=rtcs)
            p = run(t, "--upstream", "check")
            check(p.returncode == 0 and "no timed wake can be armed: " + why in p.stdout and "arm NO timed wake, and only with --no-timed-wake" in p.stdout and up_untouched(t),
                  f"--upstream check when {what}: it says no timed wake can be armed, and that go needs --no-timed-wake", p.stdout + p.stderr)
            p = run(t, "--upstream", "go")
            check(p.returncode != 0 and "no timed wake can be armed: " + why in p.stderr and "--no-timed-wake goes on without one" in p.stderr and "Nothing written" in p.stderr and up_untouched(t),
                  f"--upstream go when {what}: it stops with nothing written, naming --no-timed-wake", p.stdout + p.stderr)
            p = run(t, "--upstream", "go", "--no-timed-wake")
            kinds = [e[0] for e in events(t)]
            check(p.returncode == 0 and "3. NO TIMED WAKE IS ARMED (--no-timed-wake). The power button, a key or the lid are the wakes" in p.stdout
                  and not any(k.startswith("rtcwake") for k in kinds) and raw(t, "state") == "mem\n" and "no timed wake" in raw(t, "kmsg"),
                  f"--upstream go --no-timed-wake when {what}: it says no timed wake is armed and what the wakes are, calls rtcwake not at all, and makes the attempt",
                  p.stdout + p.stderr)
    # An RTC that would take the alarm and wake nothing (Pullfrog on #138): rtcwake -m no doesn't look at whether the
    # RTC's device is a wake source, and the stub here takes any alarm. check and go go by the same finding.
    for what, wake, reads in (("its device/power/wakeup reads disabled", "disabled", "reads disabled"), ("it has no device/power/wakeup", None, "reads nothing: there is no such file"),
                              ("its device/power/wakeup reads something else", "enabled?", "reads enabled?")):
        with tempfile.TemporaryDirectory() as t:
            up_setup(t, rtcs={"rtc0": (SMC, True), "rtc1": (PMU, True, wake)})
            why = f'not enabled as a wake source: rtc1 "{PMU}" (its device/power/wakeup {reads})'
            p = run(t, "--upstream", "check")
            check(p.returncode == 0 and "no timed wake can be armed: " + why in p.stdout and "arm NO timed wake, and only with --no-timed-wake" in p.stdout and up_untouched(t),
                  f"--upstream check when the PMU's RTC is there and {what}: no timed wake can be armed, and why", p.stdout + p.stderr)
            for args in ((), ("--rtc", "rtc1")):
                p = run(t, "--upstream", "go", *args)
                check(p.returncode != 0 and "no timed wake can be armed: " + why in p.stderr and "it would wake nothing" in p.stderr and "Nothing written" in p.stderr
                      and up_untouched(t) and not any(e[0].startswith("rtcwake") for e in events(t)),
                      f"--upstream go {' '.join(args)} when {what}: it stops with nothing written, though rtcwake would have taken the alarm", p.stdout + p.stderr)
            p = run(t, "--upstream", "go", "--no-timed-wake")
            check(p.returncode == 0 and "NO TIMED WAKE IS ARMED (--no-timed-wake)" in p.stdout and not any(e[0].startswith("rtcwake") for e in events(t)) and raw(t, "state") == "mem\n",
                  f"    --no-timed-wake is the way on: no alarm, and the attempt is made", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, rtcs={"rtc0": (PMU, True, "disabled"), "rtc1": (SMC, True), "rtc2": ("apple-pmu-rtc", True)})
        p = run(t, "--upstream", "go")
        kinds = [e[0] for e in events(t)]
        check(p.returncode == 0 and "rtcwake -d rtc2 -m no -s 60" in kinds and not any("rtc0" in k for k in kinds),
              "--upstream go with two RTCs named as the PMU's, one of them not a wake source: the one that is, is armed", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, rtcs={"rtc0": (SMC, True, "disabled"), "rtc1": (PMU, True)})
        p = run(t, "--upstream", "go", "--rtc", "rtc0")
        check(p.returncode != 0 and 'not enabled as a wake source: rtc0 "' + SMC + '" (its device/power/wakeup reads disabled)' in p.stderr and up_untouched(t),
              "--upstream go --rtc rtc0, named by the owner and not a wake source: refused all the same", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t, rtcs={"rtc0": (SMC, True), "rtc1": (PMU, True), "rtc2": ("apple-pmu-rtc", True)})
        p = run(t, "--upstream", "go", "--rtc", "rtc2")
        kinds = [e[0] for e in events(t)]
        check(p.returncode == 0 and "rtcwake -d rtc2 -m no -s 60" in kinds and "rtcwake -d rtc2 -m disable" in kinds and 'rtc2, named "apple-pmu-rtc" (--rtc)' in p.stdout,
              "--upstream go --rtc rtc2 with two candidates: the named one is armed", p.stdout + p.stderr)
        write(f"{t}/state", "")
        p = run(t, "--upstream", "go", "--rtc=rtc0")
        check(p.returncode == 0 and "rtcwake -d rtc0 -m no -s 60" in [e[0] for e in events(t)], "    --rtc=rtc0, an RTC not named as the PMU's: armed on the owner's word", p.stdout + p.stderr)
        n = len(events(t))
        write(f"{t}/state", "")
        os.remove(f"{t}/kmsg")
        p = run(t, "--upstream", "go", "--rtc", "rtc7")
        check(p.returncode != 0 and "there is no rtc7 with a" in p.stderr and "Nothing written" in p.stderr and raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg"),
              "    --rtc rtc7, which isn't there: it stops with nothing written", p.stdout + p.stderr)
    # --no-timed-wake with the PMU's RTC there: the owner's word is that no alarm is armed.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        p = run(t, "--upstream", "go", "--no-timed-wake")
        check(p.returncode == 0 and "NO TIMED WAKE IS ARMED (--no-timed-wake)" in p.stdout and not any(e[0].startswith("rtcwake") for e in events(t)) and raw(t, "state") == "mem\n",
              "--upstream go --no-timed-wake with the PMU's RTC there: no alarm is armed, as told", p.stdout + p.stderr)


def upstream_stops():
    def go(t, *args):
        p = run(t, "--upstream", "go", *args)
        return p, [e[0] for e in events(t)]

    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "fail-save-1")
        p, kinds = go(t)
        check(p.returncode != 0 and "the save failed" in p.stderr and "No suspend asked for" in p.stderr and raw(t, "state") == "" and not any(k.startswith("rtcwake") for k in kinds)
              and not os.path.exists(f"{t}/kmsg"), "--upstream go when the save fails: no record, no attempt; no alarm armed, nothing marked", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "fail-rtcwake")
        p, kinds = go(t)
        check(p.returncode != 0 and "rtcwake couldn't arm rtc1" in p.stderr and raw(t, "state") == "" and not os.path.exists(f"{t}/kmsg"),
              "--upstream go when rtcwake fails: it stops (a timed wake was expected), nothing marked or suspended", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "mailbox-gone-after-arm")
        p, kinds = go(t)
        check(p.returncode != 0 and "mailbox-node is no longer there. No suspend asked for" in p.stderr and raw(t, "state") == "" and "rtcwake -d rtc1 -m disable" in kinds
              and kinds.count("save save") == 1,
              "--upstream go when the mailbox node is gone at the last look, after the alarm was armed: no suspend, and the alarm is switched off", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        os.remove(f"{t}/state")
        os.makedirs(f"{t}/state")
        p, kinds = go(t)
        check(p.returncode != 0 and "THE WRITE OF mem FAILED after " in p.stdout and kinds.count("save save") == 2 and "rtcwake -d rtc1 -m disable" in kinds
              and "mem_sleep is left as it is" in p.stdout,
              "--upstream go when the write of mem fails: said with the error; the log's lines, the second save and the alarm's switching-off all the same; exit non-zero",
              p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        flag(t, "fail-save-2")
        p, kinds = go(t)
        check(p.returncode != 0 and "the save after the attempt failed" in p.stderr and "saved this boot's log again" not in p.stdout and raw(t, "state") == "mem\n",
              "--upstream go when the save after the attempt fails: said, exit non-zero", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        write(f"{t}/pm_test", "none core processors platform [devices] freezer\n")
        for cmd in ("check", "go"):
            p = run(t, "--upstream", cmd)
            check("NOTE:" in p.stdout and "not a real one" in p.stdout, f"--upstream {cmd} with pm_test set: the note that a suspend would be a test of one", p.stdout + p.stderr)
    # The reference's commands in this boot, and the upstream ones in the reference's: each says what it misses.
    with tempfile.TemporaryDirectory() as t:
        up_setup(t)
        p = run(t, "go")
        check(p.returncode != 0 and "this kernel doesn't have the reference's driver" in p.stdout and raw(t, "state") == "",
              "ref-sleep go (the reference's) in the upstream kernel's boot: refused for the reference's own preconditions, nothing written", p.stdout + p.stderr)
    with tempfile.TemporaryDirectory() as t:
        setup(t)
        p = run(t, "--upstream", "go", "--xart-writable-ok", "--no-timed-wake")
        check(p.returncode != 0 and p.stdout.count("NOT OK") >= 3 and untouched(t), "ref-sleep --upstream go in the reference kernel's boot: refused, nothing written", p.stdout + p.stderr)


def source():
    src = open(TOOL).read()
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    check(not any(w in code for w in ("insmod", "modprobe", "rmmod", "boot.bin", "ref-loader", "/boot", "grub")),
          "ref-sleep's code never loads or unloads a module and names nothing of the loader or the boot partition")
    check(code.count('> "$STATE"') == 2 and code.count('> "$ENABLE"') == 1 and code.count('> "$MEM_SLEEP"') == 3,
          "    it has one write to state in each of its two modes, one to enable, and three to mem_sleep (deep in each mode, and the reference mode's putting-back)")
    up = code[code.index("up_go() {"):]
    check('"$ENABLE"' not in up and "mem_prev=" not in up and up.count('> "$MEM_SLEEP"') == 1 and up.count('> "$STATE"') == 1,
          "    the upstream go never touches the reference driver's enable and never sets a selection to put back")
    words = [l for f in ("ref-sleep", "test-kernel", "sleep-drain-safe") for l in open(os.path.join(ROOT, f)).read().splitlines() if l.startswith("MASK_WORDS=")]
    check(words == [f'MASK_WORDS="{MASKS}"'] * 3, "ref-sleep, test-kernel and sleep-drain-safe have the same five mask words", str(words))
    inst, un = open(os.path.join(ROOT, "install.sh")).read(), open(os.path.join(ROOT, "uninstall.sh")).read()
    check("ref-sleep" not in inst and "ref-sleep" not in un, "install.sh doesn't install ref-sleep: it is run by its full path")


def main():
    happy()
    one_at_a_time()
    preconditions()
    go_stops()
    wake_source()
    selection_before()
    upstream_happy()
    upstream_preconditions()
    upstream_store()
    upstream_wake()
    upstream_stops()
    source()
    print("all ok" if not fails else f"{fails} failed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
