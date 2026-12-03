#!/usr/bin/python3 -I
"""Hardware-free checks for direct/dark-crumbs, the reader of the s2rdw kernel's dark-wake crumbs.

  python3 -I -B tests/dark_crumbs_test.py      (from the repo root)

The decoder is checked against the kernel code it reads: the crumb writer is taken out of the
archived patch (results/dw-20261203/kernel-dark-wake.patch, kernel/power/suspend.c's part), compiled
in user space with a six-byte array in the PMU's place, and what it leaves there is decoded. A run
that ends in a reset is one Corey has to restart the Mac for: a decoder that reads the bytes in
another order than the kernel writes them would waste it.
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "direct", "dark-crumbs")
PATCH = os.path.join(ROOT, "results", "dw-20261203", "kernel-dark-wake.patch")
failed = 0


def check(cond, what, detail=""):
    global failed
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        failed += 1
        if detail:
            print("     " + str(detail))


def tool(*args):
    p = subprocess.run([sys.executable, "-I", "-B", TOOL, *args], capture_output=True, text=True)
    return p.returncode, p.stdout, p.stderr


def row(six):
    """A 0x6000 row with the six crumb bytes at 0x6009..0x600e and the loader's mark at 0x6008."""
    r = [0x00, 0x30, 0x00, 0x30, 0, 0, 0, 0, 0xA0] + list(six) + [0]
    return [f"{b:02x}" for b in r]


def kernel_writer():
    """The added lines of suspend.c in the patch, from the crumbs' state to the end of the panic notifier."""
    text = open(PATCH).read()
    m = re.search(r"^diff --git i/kernel/power/suspend\.c .*?(?=^diff --git |\Z)", text, re.S | re.M)
    if not m:
        sys.exit("the patch has no kernel/power/suspend.c part")
    added = "\n".join(line[1:] for line in m.group(0).splitlines() if line.startswith("+") and not line.startswith("+++"))
    m = re.search(r"^bool pm_dark_trace;\n.*?^static int dark_panic\(.*?^\}\n", added + "\n", re.S | re.M)
    if not m:
        sys.exit("can't find the crumb writer in the patch")
    return m.group(0)


def kernel_switches():
    """include/linux/suspend.h's two inline functions in the patch: what is traced at which level."""
    text = open(PATCH).read()
    m = re.search(r"^diff --git i/include/linux/suspend\.h .*?(?=^diff --git |\Z)", text, re.S | re.M)
    if not m:
        sys.exit("the patch has no include/linux/suspend.h part")
    added = "\n".join(line[1:] for line in m.group(0).splitlines() if line.startswith("+") and not line.startswith("+++"))
    out = []
    for name in ("pm_dark_tracing", "pm_dark_one_at_a_time"):
        f = re.search(r"^static inline bool %s\(void\)\n\{\n.*?^\}\n" % name, added + "\n", re.S | re.M)
        if not f:
            sys.exit(f"can't find {name}() in the patch")
        out.append(f.group(0))
    return "".join(out)


HARNESS = r"""
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint16_t u16;
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x, v) ((x) = (v))
#define NOTIFY_DONE 0
#define pr_info(...) ((void)0)
struct notifier_block;
static int panic_on_oops;
#define DEFINE_MUTEX(n) int n
#define mutex_lock(m) ((void)(m))
#define mutex_unlock(m) ((void)(m))
#define core_param(a, b, c, d)
#define EXPORT_SYMBOL_GPL(x)
#define min_t(t, a, b) ((t)(a) < (t)(b) ? (t)(a) : (t)(b))
#define PM_SUSPEND_ON 0
static int pm_suspend_target_state;
/* The wake's dark flag (pm_dark_wake()), on until "q"; pm_dark_trace and pm_dark_level are the patch's own. */
extern bool pm_dark_trace;
extern int pm_dark_level;
static int tracing = 1;
static bool pm_dark_wake(void) { return tracing; }
%s
/* lib/crc16.c's: CRC-16/ARC, bit by bit */
static u16 crc16(u16 crc, const void *p, size_t len)
{
	const u8 *b = p;
	while (len--) {
		crc ^= *b++;
		for (int i = 0; i < 8; i++)
			crc = crc & 1 ? (crc >> 1) ^ 0xa001 : crc >> 1;
	}
	return crc;
}
static u8 pmu[6];
static int writes, busy, cut = -1, deaf = -1;
/* As the sleep driver's writer: all of a record or, the lock busy, none; a panic's byte goes anyway. @cut: a reset after
 * that many writes. @deaf: the PMU doesn't take that write of a record (0: the zeroing) nor answer, and none is sent after it. */
static bool pmu_write(const u8 *rec, unsigned int n, bool atomic)
{
	int done = 0;

	if (busy && !atomic)
		return false;
	/* A whole record: the check byte zeroed first, as the sleep driver's writer does it. */
	if (n == 6) {
		if (cut >= 0 && done >= cut)
			return true;
		if (deaf == done)
			return false;
		pmu[5] = 0;
		writes++;
		done++;
	}
	for (unsigned int i = 0; i < n && i < 6; i++) {
		if (cut >= 0 && done >= cut)
			return true;
		if (n == 6 && deaf == done)
			return false;
		pmu[i] = rec[i];
		writes++;
		done++;
	}
	return true;
}
%s
int main(int argc, char **argv)
{
	/* each argument: "d PHASE NAME" a device's crumb, "s PHASE A B" a step, "f N" N filler crumbs, "q" the trace off,
	 * "b" the SPMI lock busy from here, "u" free again, "c N" a reset N bytes into every record from here, "p" a panic,
	 * "n N" the PMU doesn't take write N of every record from here (-1: it does again),
	 * "y" the dry run's trace begins as enter_state() begins it, "e" a trace ends, "o" print panic_on_oops,
	 * "l N" the level (3 until then), "D PHASE P0 P1 P2 P3" a detail record, "S" a sleep is under way,
	 * "P MESSAGE" a panic with that message, "a" print whether the devices are handled one at a time */
	pm_dark_crumb_fn = pmu_write;
	pm_dark_level = 3;
	for (int i = 1; i < argc; i++) {
		char kind = argv[i][0];
		if (kind == 'd') {
			pm_dark_crumb(strtoul(argv[i + 1], NULL, 0), argv[i + 2]);
			i += 2;
		} else if (kind == 's') {
			pm_dark_step(strtoul(argv[i + 1], NULL, 0), strtoul(argv[i + 2], NULL, 0), strtoul(argv[i + 3], NULL, 0));
			i += 3;
		} else if (kind == 'f') {
			for (unsigned long n = strtoul(argv[i + 1], NULL, 0); n; n--)
				pm_dark_crumb(0x13, "filler");
			i += 1;
		} else if (kind == 'q') {
			tracing = 0;
		} else if (kind == 'b' || kind == 'u') {
			busy = kind == 'b';
		} else if (kind == 'c') {
			cut = strtol(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'n') {
			deaf = strtol(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'p') {
			dark_panic(NULL, 0, NULL);
		} else if (kind == 'y') {
			dark_dry = 0x40;
			pm_dark_trace = true;
			pm_dark_step(0x2a, 0, 0);
		} else if (kind == 'e') {
			dark_trace_end(0);
		} else if (kind == 'o') {
			printf("oops=%%d ", panic_on_oops);
		} else if (kind == 'l') {
			pm_dark_level = strtol(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'D') {
			pm_dark_detail(strtoul(argv[i + 1], NULL, 0), strtoul(argv[i + 2], NULL, 0), strtoul(argv[i + 3], NULL, 0),
				       strtoul(argv[i + 4], NULL, 0), strtoul(argv[i + 5], NULL, 0));
			i += 5;
		} else if (kind == 'S') {
			pm_suspend_target_state = 3;
		} else if (kind == 'P') {
			dark_panic(NULL, 0, argv[i + 1]);
			i += 1;
		} else if (kind == 'a') {
			printf("oops=one%%d ", pm_dark_one_at_a_time());
		}
	}
	printf("%%02x %%02x %%02x %%02x %%02x %%02x %%d\n", pmu[0], pmu[1], pmu[2], pmu[3], pmu[4], pmu[5], writes);
	return 0;
}
"""


def main():
    # --- the crc and the name list -------------------------------------------------------------
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("dark_crumbs", TOOL)
    dc = importlib.util.module_from_spec(importlib.util.spec_from_loader("dark_crumbs", loader))
    loader.exec_module(dc)
    check(dc.crc16(b"123456789") == 0xBB3D, "crc16 is CRC-16/ARC (its check value)")
    check(dc.crc16(b"\x01") == 0xC0C1, "crc16 of one 0x01 byte is the kernel table's second entry")

    tmp = tempfile.mkdtemp(prefix="dark crumbs ")
    try:
        sysfs = os.path.join(tmp, "sys")
        for d in ("devices/platform/soc/290400000.smc/macsmc-power", "devices/platform/soc/2920a1300.spmi/spmi-0/0-0f",
                  "devices/virtual/misc/rfkill", "devices/platform/soc/no-uevent-here"):
            os.makedirs(os.path.join(sysfs, d))
        for d in ("devices/platform/soc/290400000.smc", "devices/platform/soc/290400000.smc/macsmc-power",
                  "devices/platform/soc/2920a1300.spmi/spmi-0/0-0f", "devices/virtual/misc/rfkill", "devices/platform/soc"):
            open(os.path.join(sysfs, d, "uevent"), "w").close()
        rc, out, err = tool("names", sysfs)
        check(rc == 0 and out.split("\n") == ["0-0f", "290400000.smc", "macsmc-power", "rfkill", "soc", ""],
              "names: every directory with a uevent file, by its own name, sorted", out + err)
        names = os.path.join(tmp, "names.txt")
        with open(names, "w") as f:
            f.write(out)

        # --- the kernel's writer, compiled, against the decoder -----------------------------------
        cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
        if not cc:
            sys.exit("no C compiler: the kernel's crumb writer can't be compiled")
        src = os.path.join(tmp, "writer.c")
        with open(src, "w") as f:
            f.write(HARNESS % (kernel_switches(), kernel_writer()))
        exe = os.path.join(tmp, "writer")
        p = subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused", "-o", exe, src], capture_output=True, text=True)
        check(p.returncode == 0, "the patch's crumb writer compiles in user space", p.stderr)
        if p.returncode:
            return

        def written(*args):
            o = subprocess.run([exe, *args], capture_output=True, text=True, check=True).stdout.split()
            o = [x for x in o if not x.startswith("oops=")]
            return [int(x, 16) for x in o[:6]], int(o[6])

        def oops(*args):
            return [x for x in subprocess.run([exe, *args], capture_output=True, text=True, check=True).stdout.split() if x.startswith("oops=")]

        six, n = written("d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(rc == 0 and "phase 0x22: the suspend, suspend phase, of the sleep after the dark wake" in out
              and "device: 290400000.smc\n" in out and "crumb 1 of that boot" in out and "STARTED" in out and "dry run" not in out,
              "a device's crumb from the kernel's writer names the device and the phase, and says what \"last\" means", out)
        check(n == 7, "a crumb is seven PMU writes: the check byte zeroed, then the record's six bytes", n)

        six, n = written("d", "0x22", "290400000.smc", "d", "0x22", "0-0f")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("device: 0-0f\n" in out and "crumb 2 of" in out, "the second crumb replaces the first", out)
        check(n == 14, "every crumb is the whole record again", n)

        six, _ = written("f", "300", "d", "0x11", "macsmc-power")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("crumb 301 of" in out and "device: macsmc-power" in out and "resume, noirq phase" in out,
              "a count over 255 is read from both of its bytes", out)
        check("asynchronously" in out, "a noirq resume crumb of a dark wake carries the caveat about callbacks already running", out)

        for phase, words in ((0x11, "a resume, noirq phase"), (0x12, "a resume, early phase"), (0x13, "a resume, resume phase"),
                             (0x14, "a resume, complete phase"), (0x21, "the suspend, prepare phase, of the sleep after"),
                             (0x22, "the suspend, suspend phase, of the sleep after"), (0x23, "the suspend, late phase, of the sleep after"),
                             (0x24, "the suspend, noirq phase, of the sleep after")):
            six, _ = written("d", hex(phase), "rfkill")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(rc == 0 and words in out and "device: rfkill" in out, f"phase {phase:#04x} reads as \"{words}\"", out)

        six, _ = written("d", "0x13", "soc", "s", "0x20", "1", "0")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("suspending again" in out and "re-entry 1" in out and "device:" not in out, "the step 0x20 with its re-entry number", out)
        six, _ = written("s", "0x28", "0", "0")
        rc, out, _ = tool("decode", *row(six))
        check("prepare and suspend callbacks were done" in out and "no late or noirq callback had started" in out and "0x8308" in out,
              "the step 0x28: prepare and suspend done, late and noirq still to come, the driver's notes next", out)
        six, _ = written("s", "0x2e", "16", "0")
        rc, out, _ = tool("decode", *row(six))
        check("the devices' suspend failed with error -16" in out, "the step 0x2e with its error", out)
        six, _ = written("s", "0x2f", "0", "1")
        rc, out, _ = tool("decode", *row(six))
        check("result 0;" in out and "its wake was dark" in out and "saved before the run" in out, "the step 0x2f: result 0, a dark wake, and the stale-record caveat", out)
        six, _ = written("s", "0x2f", "16", "0")
        rc, out, _ = tool("decode", *row(six))
        check("result -16;" in out and "a full one" in out, "the step 0x2f: an error, a full wake", out)

        six, n = written("q", "d", "0x22", "soc", "s", "0x20", "1", "0")
        check(six == [0] * 6 and n == 0, "the kernel's writer writes nothing while no dark wake is traced", (six, n))

        # --- a busy SPMI controller, a reset inside a record, a panic --------------------------------
        six, n = written("d", "0x13", "soc", "b", "s", "0x20", "1", "0", "d", "0x21", "rfkill", "u", "d", "0x21", "0-0f")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(n == 14 and "prepare phase" in out and "device: 0-0f\n" in out and "crumb 4 of" in out,
              "records the busy controller refused leave nothing, and the next one has its own phase and a count that skipped them", out)
        six, n = written("d", "0x13", "soc", "b", "d", "0x22", "rfkill")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(n == 7 and "resume phase" in out and "device: soc\n" in out and "crumb 1 of" in out,
              "with the controller busy to the end, the last whole record stands", out)
        for cut in range(1, 7):
            six, _ = written("d", "0x13", "soc", "c", str(cut), "d", "0x22", "290400000.smc")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(rc == 0 and out.startswith("not a whole record") and "cut a record short" in out and "device:" not in out,
                  f"a reset after {cut} of a record's seven writes: said to be cut short, no device named", out)
        # Pullfrog on #159: phase 0x22 at count 2, then 0x23 at count 3: both changed bytes flip bit 0, which an XOR
        # over the bytes alone doesn't see. The zeroed check byte does.
        for cut in range(1, 7):
            six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "c", str(cut), "d", "0x23", "rfkill")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(rc == 0 and out.startswith("not a whole record") and "device:" not in out,
                  f"0x22 at count 2 to 0x23 at count 3, a reset after {cut} writes: not read as the old device in the new phase", out)
        six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "c", "0", "d", "0x23", "rfkill")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("suspend phase" in out and "device: 290400000.smc" in out and "crumb 2 of" in out,
              "a reset before a record's first write leaves the one before it whole", out)
        # Pullfrog on #159: a byte the PMU didn't take mustn't be followed by the rest and a check byte that passes.
        six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "n", "0", "d", "0x23", "rfkill")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("suspend phase" in out and "device: 290400000.smc" in out and "crumb 2 of" in out,
              "the zeroing not taken by the PMU: nothing more is sent, the record before stands", out)
        for deaf in range(1, 7):
            six, n = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "n", str(deaf), "d", "0x23", "rfkill")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(n == 14 + deaf and out.startswith("not a whole record") and "device:" not in out,
                  f"write {deaf} of a record not taken by the PMU: nothing is sent after it, and no device is named", (n, out))
        six, _ = written("d", "0x22", "soc", "n", "3", "d", "0x23", "rfkill", "n", "-1", "d", "0x23", "0-0f")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("late phase" in out and "device: 0-0f" in out and "crumb 3 of" in out, "the record after one the PMU dropped is whole again", out)
        six, _ = written("d", "0x22", "290400000.smc", "p")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(six[0] == 0xA2 and "PANICKED" in out and "suspend phase" in out and "device: 290400000.smc" in out,
              "a panic sets bit 7 of the phase, and the record still reads", (six, out))
        six, _ = written("d", "0x22", "290400000.smc", "p", "d", "0x11", "soc")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("PANICKED" not in out and "device: soc" in out, "the next record carries no panic mark of an earlier one", out)
        six, n = written("p")
        check(six == [0] * 6 and n == 0, "a panic before any record writes nothing", (six, n))
        six, n = written("d", "0x22", "soc", "q", "p")
        check(six[0] == 0x22, "a panic outside a traced dark wake leaves the record as it is", six)
        six, n = written("b", "d", "0x22", "soc", "p")
        check(six == [0] * 6, "a panic with no record written (the controller was busy) writes nothing", six)

        # --- the dry run, and an oops made a panic while a trace runs ---------------------------------
        six, n = written("q", "y")
        rc, out, _ = tool("decode", *row(six))
        check(six[0] == 0x6A and n == 7 and "dry run had started" in out and "bit 6" in out, "the dry run's first record is 0x2a with bit 6", (six, out))
        six, _ = written("q", "y", "d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(six[0] == 0x62 and "in a dry run" in out and "phase 0x22: the suspend, suspend phase\n" in out and "device: 290400000.smc" in out,
              "a device's crumb in the dry run has bit 6 and reads as the dry run's", (six, out))
        six, _ = written("q", "y", "d", "0x11", "soc")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("phase 0x11: the resume, noirq phase\n" in out and "asynchronously" not in out,
              "a noirq resume crumb of the dry run has no async caveat (it was one at a time from the start)", out)
        six, _ = written("q", "y", "d", "0x22", "soc", "p")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(six[0] == 0xE2 and "PANICKED" in out and "in a dry run" in out and "device: soc" in out, "a panic in the dry run keeps both bits", (six, out))
        six, _ = written("q", "y", "d", "0x13", "soc", "s", "0x2f", "0", "0", "e", "d", "0x11", "rfkill")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(six[0] == 0x6F and "a traced sleep was over, result 0; its wake was a full one" in out,
              "after the dry run ends, with no dark wake, nothing more is written", (six, out))
        check(oops("o", "d", "0x22", "soc", "o", "e", "o") == ["oops=0", "oops=1", "oops=0"],
              "an oops is a panic from a trace's first crumb to its end, and what it was before after it",
              oops("o", "d", "0x22", "soc", "o", "e", "o"))
        check(oops("b", "d", "0x22", "soc", "o", "e", "o") == ["oops=1", "oops=0"], "also when the record itself wasn't written",
              oops("b", "d", "0x22", "soc", "o", "e", "o"))

        # --- the levels: nothing at 0, no crumb in late, noirq and early below 3, one at a time from 2 ---
        six, n = written("l", "0", "y", "d", "0x21", "soc", "d", "0x22", "soc", "d", "0x24", "soc", "s", "0x28", "0", "0", "p")
        check(six == [0] * 6 and n == 0, "level 0: a trace asked for, a dark wake, a panic outside a sleep: nothing is written", (six, n))
        check(oops("l", "0", "o", "d", "0x22", "soc", "o", "a") == ["oops=0", "oops=0", "oops=one0"],
              "level 0: an oops stays what it was, and the devices keep their usual order", oops("l", "0", "o", "d", "0x22", "soc", "o", "a"))
        for level, one in ((1, 0), (2, 1)):
            six, n = written("l", str(level), "d", "0x22", "290400000.smc", "d", "0x23", "soc", "d", "0x24", "soc", "d", "0x11", "soc", "d", "0x12", "soc")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(n == 7 and "suspend phase" in out and "device: 290400000.smc" in out and "crumb 1 of" in out,
                  f"level {level}: no crumb in the late, noirq and early phases, and none counted", (n, out))
            six, n = written("l", str(level), "d", "0x21", "soc", "d", "0x22", "soc", "d", "0x13", "soc", "d", "0x14", "rfkill", "s", "0x28", "0", "0")
            check(n == 35, f"level {level}: prepare, suspend, resume, complete and the steps are written", n)
            check(oops("l", str(level), "a", "q", "a") == [f"oops=one{one}", "oops=one0"],
                  f"level {level}: the devices are {'handled one at a time while a trace runs' if one else 'in their usual order'}", oops("l", str(level), "a", "q", "a"))
        check(oops("a", "q", "a") == ["oops=one1", "oops=one0"], "level 3: one at a time while a trace runs, not after it", oops("a", "q", "a"))
        check("Below level 3" in tool("decode", "--names", names, *row(written("d", "0x22", "soc")[0]))[1],
              "a device's crumb says what the lower levels leave out")

        # --- the detail records: at any level, without the lock, and the panic's bit after them ------
        six, n = written("l", "0", "q", "b", "D", "0x31", "110", "0xff", "4", "0xff", "P", "SEP SLEEP failed after send: ret -110 reply_valid 0 result 0xff state 0xff")
        rc, out, _ = tool("decode", *row(six))
        check(six[0] == 0xB1 and n == 8 and "PANICKED" in out and "sleep request FAILED" in out and "-110 (ETIMEDOUT)" in out
              and "no answer was read" in out and "the wait for the answer ran out" in out and "actual 0xf, target 0xf" in out,
              "0x31 at level 0 with the controller's lock busy: written, the panic adds its bit, and it reads as the enclave's failure", (six, n, out))
        six, _ = written("D", "0x31", "121", "3", "1", "0x0f")
        rc, out, _ = tool("decode", *row(six))
        check("-121 (EREMOTEIO)" in out and "result reads 0x03" in out and "the enclave answered" in out and "no answer" not in out
              and "no panic mark" in out, "0x31 with an answer that reports an error, and no panic bit said as such", out)
        six, _ = written("D", "0x32", "110", "0", "2", "0xf4", "P", "x")
        rc, out, _ = tool("decode", *row(six))
        check(six[0] == 0xB2 and "did NOT power-gate" in out and "DEV_DISABLE" in out and "actual 0xf, target 0x4" in out, "0x32 reads as the gate that didn't close", out)
        msg = "Apple committed sleep returned without physical wake: -16"
        six, n = written("l", "0", "q", "S", "P", msg)
        rc, out, _ = tool("decode", *row(six))
        check(six[0] == 0xBE and n == 7 and repr(msg) in out and "57 characters" in out,
              "a panic in a sleep with nothing traced leaves its message's crc, length and first character, and the reader finds the message", (six, out))
        again, _ = written("l", "0", "q", "S", "P", msg, "S", "P", msg)
        check(again == six and "has no count" in out and "0x8308" in out,
              "the same panic twice leaves the same bytes, and the reader says a detail record can't tell a kept one from a repeat", (again, out))
        six, n = written("l", "0", "q", "P", msg)
        check(six == [0] * 6 and n == 0, "a panic outside a sleep, nothing traced, writes nothing", (six, n))
        six, _ = written("l", "0", "q", "S", "P", "something nobody listed")
        rc, out, _ = tool("decode", *row(six))
        check("none of the messages known here fits" in out and "23 characters" in out, "a message that isn't in the reader's list is said, not guessed", out)
        six, _ = written("l", "0", "q", "S", "P", "x" * 300)
        rc, out, _ = tool("decode", *row(six))
        check("255 characters or more" in out, "a long message's length is capped", out)
        six, _ = written("d", "0x22", "290400000.smc", "S", "P", msg)
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(six[0] == 0xA2 and "device: 290400000.smc" in out, "a panic while a trace runs keeps the crumb, and only adds its bit", (six, out))
        rc, out, _ = tool("decode", *row([0x35, 1, 2, 3, 4, 0x80 | (0x5A ^ 0x35 ^ 1 ^ 2 ^ 3 ^ 4)]))
        check("detail 0x35: not one the kernel writes" in out and "01 02 03 04" in out, "a detail phase the kernel doesn't write shows its four values", out)
        text = open(PATCH).read()
        check(text.count("pm_dark_detail(0x31, -ret, c->reply_result,") == 1 and text.count("pm_dark_detail(0x32, -c->gate_ret, 0,") == 1
              and text.index("pm_dark_detail(0x31,") < text.index('panic("SEP SLEEP failed after send') and
              text.index("pm_dark_detail(0x32,") < text.index('panic("SEP SLEEP did not gate after send'),
              "the patch writes 0x31 and 0x32 before the enclave's two panics, with the values the reader takes them for")
        check("+int pm_dark_level;\n" in text and "+static bool pm_dark_dry_run;\n" in text,
              "the patch leaves the level at 0 and the dry run off until they are asked for")

        # --- the decoder alone ---------------------------------------------------------------------
        rc, out, _ = tool("decode", *row([0] * 6))
        check(rc == 0 and out.startswith("no crumbs"), "six zero bytes: no crumbs", out)
        six, _ = written("d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", *row(six))
        check(rc == 0 and "no --names file" in out and "crc16 0x" in out, "without --names the crc is shown, no device", out)
        six, _ = written("d", "0x22", "not-in-the-list")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("none of the 5 names" in out, "a crc no listed name has is said, not guessed", out)
        rc, out, _ = tool("decode", *row([0xB1, 0xC1, 0xDF, 0xE1, 0, 0]))
        check(rc == 0 and out.startswith("not a whole record") and "panicked while a record" in out
              and "Incomplete or not the kernel's" in out and "something else wrote here and left 0" in out,
              "the loader's own crumb values aren't read as the kernel's nor as a reset for certain, and bit 7 in a record that doesn't check is said", out)
        rc, out, _ = tool("decode", *row([0x22, 0x01, 0x00, 0x34, 0x12, 0xEE]))
        check(rc == 0 and out.startswith("not a whole record") and "aren't a record of the kernel's" in out,
              "a record of the first layout (ee at 0x600e) isn't read as this one's", out)
        junk = [0x15, 1, 0, 2, 3]
        rc, out, _ = tool("decode", *row(junk + [0x80 | (0x5A ^ 0x15 ^ 1 ^ 0 ^ 2 ^ 3)]))
        check(rc == 0 and "not one the kernel writes" in out, "a phase the kernel doesn't write, with a passing check byte, is said", out)
        six, _ = written("d", "0x22", "290400000.smc")

        line = "0x6000: " + " ".join(row(six)) + " "
        rc, out, _ = tool("decode", "--names", names, line)
        rc2, out2, _ = tool("decode", "--names", names, *line.split())
        check(rc == 0 and rc2 == 0 and out == out2 and "phase 0x22" in out, "the whole line of `sleep-test notes`, as one argument or many", out + out2)
        rc, out, err = tool("decode", *row(six)[:15])
        check(rc == 2 and "16 bytes" in err and not out, "fifteen bytes are refused", err)
        rc, out, err = tool("decode", *(row(six)[:15] + ["zz"]))
        check(rc == 2 and not out, "a word that isn't hex is refused", err)
        rc, out, err = tool("decode", *(row(six)[:15] + ["123"]))
        check(rc == 2 and "not a byte" in err, "a word that isn't two digits is refused", err)
        rc, out, err = tool()
        check(rc == 2 and "dark-crumbs decode" in err, "no arguments: the usage, exit 2", err)

        # --- the patch and the reader agree on where the bytes are -----------------------------------
        text = open(PATCH).read()
        check("#define PMU_DARK_BASE\t\t0x6009" in text and "#define PMU_DARK_BYTES\t\t6" in text
              and "ok = apple_sleep_dark_put(s, PMU_DARK_BYTES - 1, 0);" in text and "for (i = 0; ok && i < n; i++)\n+\t\tok = apple_sleep_dark_put(s, i, rec[i]);" in text
              and text.index("ok = apple_sleep_dark_put(s, PMU_DARK_BYTES - 1, 0);") < text.index("ok = apple_sleep_dark_put(s, i, rec[i]);"),
              "the patch zeroes the check byte, then writes a record's bytes in order from 0x6009 and stops at the first that fails, the row's bytes 9..14 as the reader takes them")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


main()
print("FAILED: %d" % failed if failed else "all passed")
sys.exit(1 if failed else 0)
