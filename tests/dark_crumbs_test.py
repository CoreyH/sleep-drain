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
    """The added lines of suspend.c in the patch, from the crumbs' state to the end of pm_dark_step()."""
    text = open(PATCH).read()
    m = re.search(r"^diff --git i/kernel/power/suspend\.c .*?(?=^diff --git |\Z)", text, re.S | re.M)
    if not m:
        sys.exit("the patch has no kernel/power/suspend.c part")
    added = "\n".join(line[1:] for line in m.group(0).splitlines() if line.startswith("+") and not line.startswith("+++"))
    m = re.search(r"^bool pm_dark_trace;\n.*?^void pm_dark_step\(.*?^\}\n", added + "\n", re.S | re.M)
    if not m:
        sys.exit("can't find the crumb writer in the patch")
    return m.group(0)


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
#define DEFINE_MUTEX(n) int n
#define mutex_lock(m) ((void)(m))
#define mutex_unlock(m) ((void)(m))
#define core_param(a, b, c, d)
static int tracing = 1;
static bool pm_dark_tracing(void) { return tracing; }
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
static int writes;
static void pmu_write(u8 off, u8 val, bool atomic) { (void)atomic; if (off < 6) pmu[off] = val; writes++; }
%s
int main(int argc, char **argv)
{
	/* each argument: "d PHASE NAME" a device's crumb, "s PHASE A B" a step, "f N" N filler crumbs */
	pm_dark_crumb_fn = pmu_write;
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
            f.write(HARNESS % kernel_writer())
        exe = os.path.join(tmp, "writer")
        p = subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused", "-o", exe, src], capture_output=True, text=True)
        check(p.returncode == 0, "the patch's crumb writer compiles in user space", p.stderr)
        if p.returncode:
            return

        def written(*args):
            o = subprocess.run([exe, *args], capture_output=True, text=True, check=True).stdout.split()
            return [int(x, 16) for x in o[:6]], int(o[6])

        six, n = written("d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check(rc == 0 and "phase 0x22: the sleep after the dark wake, suspend phase" in out and "device: 290400000.smc\n" in out
              and "crumb 1 of that boot" in out, "a device's crumb from the kernel's writer names the device and the phase", out)
        check(n == 5, "the first crumb is five PMU writes (the phase, the crc, the count)", n)

        six, n = written("d", "0x22", "290400000.smc", "d", "0x22", "0-0f")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("device: 0-0f\n" in out and "crumb 2 of" in out, "the second crumb replaces the first", out)
        check(n == 9, "a crumb in the same phase is four PMU writes", n)

        six, _ = written("f", "300", "d", "0x11", "macsmc-power")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("crumb 301 of" in out and "device: macsmc-power" in out and "resume, noirq phase" in out,
              "a count over 255 is read from both of its bytes", out)

        for phase, words in ((0x11, "resume, noirq"), (0x12, "resume, early"), (0x13, "resume, resume"), (0x14, "resume, complete"),
                             (0x21, "dark wake, prepare"), (0x22, "dark wake, suspend"), (0x23, "dark wake, late"),
                             (0x24, "dark wake, noirq")):
            six, _ = written("d", hex(phase), "rfkill")
            rc, out, _ = tool("decode", "--names", names, *row(six))
            check(rc == 0 and words in out and "device: rfkill" in out, f"phase {phase:#04x} reads as \"{words}\"", out)

        six, _ = written("d", "0x13", "soc", "s", "0x20", "1", "0")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("suspending again" in out and "re-entry 1" in out and "device:" not in out, "the step 0x20 with its re-entry number", out)
        six, _ = written("s", "0x28", "0", "0")
        rc, out, _ = tool("decode", *row(six))
        check("every device was suspended" in out and "0x8308" in out, "the step 0x28 points at the driver's notes", out)
        six, _ = written("s", "0x2e", "16", "0")
        rc, out, _ = tool("decode", *row(six))
        check("the devices' suspend failed with error -16" in out, "the step 0x2e with its error", out)
        six, _ = written("s", "0x2f", "0", "1")
        rc, out, _ = tool("decode", *row(six))
        check("result 0" in out and "dark again" in out, "the step 0x2f: result 0, dark again", out)
        six, _ = written("s", "0x2f", "16", "0")
        rc, out, _ = tool("decode", *row(six))
        check("result -16" in out and "a full one" in out, "the step 0x2f: an error, a full wake", out)

        six, n = written("q", "d", "0x22", "soc", "s", "0x20", "1", "0")
        check(six == [0] * 6 and n == 0, "the kernel's writer writes nothing while no dark wake is traced", (six, n))

        # --- the decoder alone ---------------------------------------------------------------------
        rc, out, _ = tool("decode", *row([0] * 6))
        check(rc == 0 and out.startswith("no crumbs"), "six zero bytes: no crumbs", out)
        six, _ = written("d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--names", names, *row(six[:5] + [0xEE]))
        check("PANICKED" in out and "device: 290400000.smc" in out, "0x600e = ee is a panic, and the place is still read", out)
        rc, out, _ = tool("decode", *row(six))
        check(rc == 0 and "no --names file" in out and "crc16 0x" in out, "without --names the crc is shown, no device", out)
        six, _ = written("d", "0x22", "not-in-the-list")
        rc, out, _ = tool("decode", "--names", names, *row(six))
        check("none of the 5 names" in out, "a crc no listed name has is said, not guessed", out)
        rc, out, _ = tool("decode", *row([0xB1, 0xC1, 0xDF, 0xE1, 0, 0]))
        check(rc == 0 and "not one of the kernel's" in out, "the loader's own crumb values aren't read as the kernel's", out)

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
        check("#define PMU_DARK_BASE\t\t0x6009" in text and "#define PMU_DARK_BYTES\t\t6" in text,
              "the patch writes six bytes from 0x6009, the row's bytes 9..14 as the reader takes them")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


main()
print("FAILED: %d" % failed if failed else "all passed")
sys.exit(1 if failed else 0)
