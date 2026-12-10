#!/usr/bin/python3 -I
"""Hardware-free checks for direct/dark-crumbs, the reader of the s2rdw and s2rhd kernels' dark-wake crumbs.

  python3 -I -B tests/dark_crumbs_test.py      (from the repo root)

The decoder is checked against the kernel code it reads: the crumb writer is taken out of the
archived patch (results/dw-20261203/kernel-dark-wake.patch, kernel/power/suspend.c's part), compiled
in user space with a six-byte array in the PMU's place, and what it leaves there is decoded. A run
that ends in a reset is one Corey has to restart the Mac for: a decoder that reads the bytes in
another order than the kernel writes them would waste it.

The s2rhd kernel's patch (results/hd-20261207/kernel-head-dark-wake.patch) puts the record's bytes
where a restart leaves the ones that matter. Its suspend.c part must be the first patch's but for
one line, so the checks above stand for it; its PMU writer (drivers/soc/apple/sleep.c's part) is
compiled as it is, with the SPMI exchange in an array's place, and read back through the decoder
in the same boot and as after a restart (0x600d and 0x600e zero).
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
HEAD_PATCH = os.path.join(ROOT, "results", "hd-20261207", "kernel-head-dark-wake.patch")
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


def added_lines(patch, path):
    """The lines a patch adds to one file."""
    m = re.search(r"^diff --git i/%s .*?(?=^diff --git |\Z)" % re.escape(path), open(patch).read(), re.S | re.M)
    if not m:
        sys.exit(f"{patch} has no {path} part")
    return "\n".join(line[1:] for line in m.group(0).splitlines() if line.startswith("+") and not line.startswith("+++")) + "\n"


def kernel_pmu_writer():
    """drivers/soc/apple/sleep.c's part of the s2rhd patch: where a record's bytes go, the writer, the wake's reason."""
    added = added_lines(HEAD_PATCH, "drivers/soc/apple/sleep.c")
    w = re.search(r"^static const u8 sleep_dark_at\[.*?^static bool apple_sleep_dark_crumb\(.*?^\}\n", added, re.S | re.M)
    r = re.search(r"^void apple_sleep_dark_reason\(u64 record, bool read\)\n\{\n.*?^\}\n", added, re.S | re.M)
    if not w or not r:
        sys.exit("can't find the PMU writer in the s2rhd patch")
    return w.group(0) + r.group(0)


def kernel_writer(patch=PATCH):
    """The added lines of suspend.c in the patch, from the crumbs' state to the end of the panic notifier."""
    text = open(patch).read()
    m = re.search(r"^diff --git i/kernel/power/suspend\.c .*?(?=^diff --git |\Z)", text, re.S | re.M)
    if not m:
        sys.exit("the patch has no kernel/power/suspend.c part")
    added = "\n".join(line[1:] for line in m.group(0).splitlines() if line.startswith("+") and not line.startswith("+++"))
    m = re.search(r"^bool pm_dark_trace;\n.*?^static int dark_panic\(.*?^\}\n", added + "\n", re.S | re.M)
    if not m:
        sys.exit("can't find the crumb writer in the patch")
    return m.group(0)


def kernel_die():
    """suspend.c's die notifier in the s2rhd patch."""
    m = re.search(r"^static int dark_die\(.*?^\}\n", added_lines(HEAD_PATCH, "kernel/power/suspend.c"), re.S | re.M)
    if not m:
        sys.exit("can't find the die notifier in the s2rhd patch")
    return m.group(0)


def without_stuck(writer):
    """s2rhd's writer less what its third build added: the last crumb's values kept, the stuck-callback record."""
    out = writer.replace("static u8 dark_last[2];\t/* the last crumb's two values: a device's crc16, for most */\n"
                         "static u8 dark_cause[5];\t/* what the coming panic is: a detail record for its notifier to write */\n"
                         "static atomic_t dark_cause_once;\n", "", 1)
    out = out.replace("\tu8 phase = READ_ONCE(dark_phase), cause = READ_ONCE(dark_cause[0]);\n", "\tu8 phase = READ_ONCE(dark_phase);\n", 1)
    out = out.replace("\t/* The watchdog's or an oops's record, with bit 7 at once; not taken: the mark on what is there. */\n"
                      "\tif (cause) {\n"
                      "\t\tpm_dark_detail(cause | 0x80, dark_cause[1], dark_cause[2], dark_cause[3], dark_cause[4]);\n"
                      "\t\tif (READ_ONCE(dark_phase) == (cause | 0x80))\n\t\t\treturn NOTIFY_DONE;\n\t}\n", "", 1)
    out = out.replace("\tif (fn(rec, sizeof(rec), false)) {\n\t\tWRITE_ONCE(dark_phase, phase);\n\t\tWRITE_ONCE(dark_last[0], a);\n"
                      "\t\tWRITE_ONCE(dark_last[1], b);\n\t} else {\n\t\tdark_skipped++;\n\t}\n",
                      "\tif (fn(rec, sizeof(rec), false))\n\t\tWRITE_ONCE(dark_phase, phase);\n\telse\n\t\tdark_skipped++;\n", 1)
    out = out.replace("\t/* Also where no crumb of this trace was written yet: the device's two values are 0 then. */\n"
                      "\tif (!cause && !pm_dark_detail_phase(phase) && pm_dark_tracing())\n\t\tcause = dark_panic_where();\n", "", 1)
    # the seventh form's wider range of detail records (0x70 to 0x7f too)
    out = out.replace("\t/* 0x30 to 0x3f, and 0x70 to 0x7f: a crumb's phase is below 0x30, its bit 6 a dry run's */\n"
                      "\treturn (phase & 0x30) == 0x30;\n", "\treturn (phase & 0x70) == 0x30;\n", 1)
    return re.sub(r"^/\*\n \* The name kallsyms has for @addr.*?^static u8 dark_panic_where\(.*?^\}\n\n", "", out, count=1, flags=re.S | re.M)


def kernel_switches(patch=PATCH):
    """include/linux/suspend.h's two inline functions in the patch: what is traced at which level."""
    text = open(patch).read()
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
/* For s2rhd's stuck-callback and oops records: a task's stack as names, innermost first ("sched:NAME" for a function of
 * the scheduler's or a lock's), and an oops whose pc is the first of them. */
#define ARRAY_SIZE(a) (sizeof(a) / sizeof((a)[0]))
#define KSYM_SYMBOL_LEN 512
struct task_struct { int running; };
#define task_is_running(t) ((t)->running)
static const char *stack[40];
static unsigned int stack_n;
/* Frame i's function is the addresses 16 * (i + 1) + 1 .. 16 * (i + 2); a stack has its return address, which is the
 * last of them and, to the symbol lookup, the next function's first: a lookup that doesn't take 1 off gets the wrong
 * name. What an SError interrupted is a pc in the middle of its function. */
static const char *sym_at(unsigned long a) { return stack[(a - 1) / 16 - 1]; }
static unsigned int stack_trace_save_tsk(struct task_struct *t, unsigned long *e, unsigned int size, unsigned int skip)
{
	unsigned int i;

	for (i = 0; i < stack_n && i < size; i++)
		e[i] = 16 * (i + 2) - (i && (!strcmp(stack[i - 1], "el1h_64_error") || !strcmp(stack[i - 1], "el1h_64_sync")) ? 8 : 0);
	return i;
}
static unsigned int stack_trace_save(unsigned long *e, unsigned int size, unsigned int skip)
{
	return stack_trace_save_tsk(NULL, e, size, skip);
}
static int in_sched_functions(unsigned long a) { return !strncmp(sym_at(a), "sched:", 6); }
static int sprint_symbol_no_offset(char *buf, unsigned long a)
{
	return sprintf(buf, "%%s", a %% 16 ? sym_at(a) : "the_next_function");
}
struct pt_regs { unsigned long regs[31]; unsigned long pc; };
struct die_args { struct pt_regs *regs; };
#define DIE_OOPS 1
#define instruction_pointer(r) ((r)->pc)
/* address 1 is the oops's function, 2 its caller; a name that starts with "bad:" isn't in the kernel's text */
static int __kernel_text_address(unsigned long a) { return strncmp(sym_at(a), "bad:", 4) != 0; }
typedef int atomic_t;
static int atomic_xchg(atomic_t *v, int n) { int o = *v; *v = n; return o; }
static struct task_struct *current;
/* For s2rhd's sixth form: a device phase that never ends. Devices are their names; the timer is fired by hand ("K"). */
typedef int suspend_state_t;
#define PM_SUSPEND_MEM 3
struct device { const char *name; };
#define dev_name(d) ((d)->name)
#define DEFINE_RAW_SPINLOCK(n) int n
#define raw_spin_lock_irqsave(l, f) ((void)(l), (f) = 0)
#define raw_spin_unlock_irqrestore(l, f) ((void)(l), (void)(f))
static unsigned long jiffies = 1000;
#define HZ 100
#define time_before(a, b) ((long)((a) - (b)) < 0)
struct timer_list { int armed, cpu; unsigned long expires; };
#define TIMER_PINNED 0
#define __TIMER_INITIALIZER(fn, flags) { 0 }
#define timer_pending(t) ((t)->armed)
static void add_timer_on(struct timer_list *t, int cpu) { t->armed = 1; t->cpu = cpu; }
static void timer_delete_sync(struct timer_list *t) { t->armed = 0; }
#ifndef min
#define min(a, b) ((a) < (b) ? (a) : (b))
#endif
#define get_cpu() 2
#define put_cpu()
#define nr_cpu_ids 8u
#define cpu_online_mask 0
static unsigned int other_cpu;
#define cpumask_any_but(mask, cpu) other_cpu
static int panicked;
#define panic(...) ((void)(panicked = 1))
/* The second clock the phase's timer asks, and the stamp's bits (drivers/soc/apple/sleep.c's, in the head's model below). */
typedef uint64_t u64;
void apple_sleep_dark_extra(unsigned char bits);
/* ATC3's power words as the phase's timer reads them (drivers/soc/apple/sleep-t6000.h in the seventh form) */
static unsigned char words_now[2];
static int words_read;	/* 0: no sleep controller that has them, as the kernel's stub and another SoC's driver say */
static bool apple_sleep_dark_words(unsigned char out[2])
{
	out[0] = words_read ? words_now[0] : 0;
	out[1] = words_read ? words_now[1] : 0;
	return words_read;
}
static u64 clock_ns = 5000000000ull;
#define sched_clock() clock_ns
#define NSEC_PER_SEC 1000000000ull
#define NSEC_PER_MSEC 1000000ull
#define div_u64(a, b) ((a) / (b))
#define nsecs_to_jiffies(n) ((unsigned long)((n) / (NSEC_PER_SEC / HZ)))
#define time_after_eq(a, b) ((long)((a) - (b)) >= 0)
static int atomic_inc_return(atomic_t *v) { return ++*v; }
#define atomic_set(v, n) (*(v) = (n))
static void mod_timer(struct timer_list *t, unsigned long e) { t->armed = 2; t->expires = e; }
static int phase_no = 6;
#define pr_emerg(...) (printf("oops=early "))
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
#ifdef HD
		} else if (kind == 'R') {	/* "R RECORD": a wake whose SMC record reads RECORD */
			apple_sleep_dark_reason(strtoull(argv[i + 1], NULL, 0), true);
			i += 1;
		} else if (kind == 'U') {	/* a wake whose SMC record wasn't read */
			apple_sleep_dark_reason(0, false);
		} else if (kind == 'N') {	/* the PMU doesn't take the first write of the next exchange */
			deaf_once = 1;
		} else if (kind == 'A') {	/* "A N": the notes' attempt count is N */
			sleep_dark_attempt = strtoul(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'X') {	/* "X BITS": a detail record's writer leaves BITS for its stamp */
			apple_sleep_dark_extra(strtoul(argv[i + 1], NULL, 0));
			i += 1;
		} else if (kind == 'T') {	/* "T DEVICE RUNNING N FRAME...": the watchdog finds DEVICE's callback stuck;
						 * RUNNING 2: its task is the one the timer interrupted */
			struct task_struct t = { strtol(argv[i + 2], NULL, 0) == 1 };

			current = strtol(argv[i + 2], NULL, 0) == 2 ? &t : NULL;
			stack_n = strtoul(argv[i + 3], NULL, 0);
			for (unsigned int k = 0; k < stack_n; k++)
				stack[k] = argv[i + 4 + k];
			pm_dark_stuck(argv[i + 1], &t);
			i += 3 + stack_n;
		} else if (kind == 't') {	/* "t N": task N is the one running from here (0: none) */
			static struct task_struct tasks[8];
			unsigned long k = strtoul(argv[i + 1], NULL, 0);

			current = k ? &tasks[k %% 8] : NULL;
			i += 1;
		} else if (kind == 'B' || kind == 'w') {	/* "B DEVICE": the PM core starts its waits for DEVICE;
								 * "w DEVICE": a wait on DEVICE's completion starts; "-": over */
			static struct device devs[16];
			static unsigned int ndevs;
			struct device *dev = NULL;

			for (unsigned int k = 0; k < ndevs && strcmp(argv[i + 1], "-"); k++)
				if (!strcmp(devs[k].name, argv[i + 1]))
					dev = &devs[k];
			if (!dev && strcmp(argv[i + 1], "-")) {
				devs[ndevs].name = argv[i + 1];
				dev = &devs[ndevs++];
			}
			if (kind == 'B')
				pm_dark_wait_by(dev);
			else
				pm_dark_wait_on(dev);
			i += 1;
		} else if (kind == 'j' || kind == 'J') {	/* "j N": N jiffies pass; "J N": jiffies jump by N, and no time passes */
			jiffies += strtoul(argv[i + 1], NULL, 0);
			if (kind == 'j')
				clock_ns += strtoul(argv[i + 1], NULL, 0) * (NSEC_PER_SEC / HZ);
			i += 1;
		} else if (kind == 'z') {	/* "z N": which of the six phases "h" and "k" begin */
			phase_no = strtol(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'G') {	/* "G DEVICE": DEVICE's callback starts on the task that runs */
			pm_dark_started(argv[i + 1]);
			i += 1;
		} else if (kind == 'g') {	/* that task's callback returned */
			pm_dark_ended();
		} else if (kind == 'm') {	/* "m N": the code the task runs got as far as mark N */
			pm_dark_mark(strtoul(argv[i + 1], NULL, 0));
			i += 1;
		} else if (kind == 'x') {	/* "x A B": what ATC3's power words read as, in the record's two bytes */
			words_now[0] = strtoul(argv[i + 1], NULL, 0);
			words_now[1] = strtoul(argv[i + 2], NULL, 0);
			words_read = 1;
			i += 2;
		} else if (kind == 'M') {	/* "M N": pm_dark_phase_secs */
			pm_dark_phase_secs = strtoul(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'C') {	/* "C N": the other online CPU (8: there is none) */
			other_cpu = strtoul(argv[i + 1], NULL, 0);
			i += 1;
		} else if (kind == 'k' || kind == 'h') {	/* "k STATE": a device phase of a sleep to STATE begins and
								 * ends: what its timers were. "h RUNNING": a "mem" phase
								 * begins on the suspending task and stays */
			static struct task_struct st;
			struct task_struct *was = current;

			if (kind == 'h') {
				st.running = strtol(argv[i + 1], NULL, 0);
				current = &st;
			}
			dark_phase_begin(kind == 'h' ? PM_SUSPEND_MEM : strtol(argv[i + 1], NULL, 0), phase_no);
			current = was;
			if (kind == 'k') {
				printf("oops=armed%%d%%d:%%d,%%d:%%lu ", dark_phase_timers[0].armed, dark_phase_timers[1].armed,
				       dark_phase_timers[0].cpu, dark_phase_timers[1].cpu,
				       dark_phase_timers[0].armed ? dark_phase_timers[0].expires - jiffies : 0);
				dark_phase_end();
				printf("oops=after%%d%%d ", dark_phase_timers[0].armed, dark_phase_timers[1].armed);
			}
			i += 1;
		} else if (kind == 'K') {	/* "K N FRAME...": the phase's time is up, the suspending task's stack as given */
			stack_n = strtoul(argv[i + 1], NULL, 0);
			for (unsigned int k = 0; k < stack_n; k++)
				stack[k] = argv[i + 2 + k];
			dark_phase_stuck(&dark_phase_timers[0]);
			printf("oops=panicked%%d:%%d:%%lu ", panicked, dark_phase_timers[0].armed,
			       dark_phase_timers[0].armed == 2 ? dark_phase_timers[0].expires - jiffies : 0);
			i += 1 + stack_n;
		} else if (kind == 'W') {	/* "W N FRAME...": the stack the next panic's notifier finds, innermost first */
			stack_n = strtoul(argv[i + 1], NULL, 0);
			for (unsigned int k = 0; k < stack_n; k++)
				stack[k] = argv[i + 2 + k];
			i += 1 + stack_n;
		} else if (kind == 'O') {	/* "O FUNCTION CALLER": an oops in FUNCTION, called from CALLER */
			struct pt_regs regs = { .pc = 16 * 2 - 8, .regs[30] = 16 * 3 };
			struct die_args args = { &regs };

			stack[0] = argv[i + 1];
			stack[1] = argv[i + 2];
			stack_n = 2;
			dark_die(NULL, DIE_OOPS, &args);
			i += 2;
#endif
		}
	}
#ifdef HD
	printf("oops=r%%02x ", pmu[-1]);
#endif
	printf("%%02x %%02x %%02x %%02x %%02x %%02x %%d\n", pmu[0], pmu[1], pmu[2], pmu[3], pmu[4], pmu[5], writes);
	return 0;
}
"""


# In the s2rhd harness, in place of the model above: the patch's own writer over an array, 0x6008..0x600e.
HD_MODEL = r"""
#define HD 1
typedef uint32_t u32;
typedef uint64_t u64;
#define PMU_DARK_BYTES 6
struct apple_sleep { int unused; };
static struct apple_sleep the_sleep, *apple_sleep = &the_sleep;
extern bool (*pm_dark_crumb_fn)(const u8 *rec, unsigned int n, bool atomic);
static bool is_power_of_2(unsigned long n) { return n && !(n & (n - 1)); }
static unsigned int __ffs64(u64 w) { return __builtin_ctzll(w); }
/* pmu[-1] is 0x6008, with the mark an earlier loader left there */
static u8 pmu_store[7] = { 0xa0 }, *pmu = pmu_store + 1;
static int writes, busy, cut = -1, deaf = -1, deaf_once, done;
static bool apple_sleep_dark_begin(struct apple_sleep *s, bool atomic, u32 *vec)
{
	if (busy && !atomic)
		return false;
	done = 0;
	*vec = 0;
	return true;
}
static void apple_sleep_dark_end(struct apple_sleep *s, bool atomic, u32 vec)
{
}
/* @cut: a reset after that many writes of an exchange. @deaf: the PMU doesn't take that write of one (0: the first) nor answer. */
static bool apple_sleep_dark_put(struct apple_sleep *s, int off, u8 val)
{
	if (cut >= 0 && done >= cut)
		return true;
	if (deaf == done)
		return false;
	if (deaf_once && !done) {	/* the next exchange's first write isn't taken, once */
		deaf_once = 0;
		return false;
	}
	pmu[off] = val;
	writes++;
	done++;
	return true;
}
@@WRITER@@
#define pmu_write apple_sleep_dark_crumb
"""


def head_checks(tmp, cc, names):
    """The s2rhd kernel's patch: its own PMU writer, read back in the same boot and as after a restart."""
    old_line = "\t\tpm_dark_detail(0x3e | 0x80, crc, crc >> 8, min_t(size_t, len, 255), msg[0]);\n"
    new_line = "\t\tpm_dark_detail(0x3e | 0x80, crc, msg[0], crc >> 8, min_t(size_t, len, 255));\n"
    hw = kernel_writer(HEAD_PATCH)
    check(hw.count(new_line) == 1 and without_stuck(hw) != hw and without_stuck(hw).replace(new_line, old_line) == kernel_writer()
          and kernel_switches(HEAD_PATCH) == kernel_switches(),
          "s2rhd's suspend.c writer and level switches are the first patch's but for the order of 0x3e's values, the last "
          "crumb's values kept and the stuck-callback record")
    hw += kernel_die()
    a, b = HARNESS.index("static u8 pmu[6];"), HARNESS.index("%s\nint main(")
    src = os.path.join(tmp, "head-writer.c")
    with open(src, "w") as f:
        f.write((HARNESS[:a] + HD_MODEL.replace("%", "%%").replace("@@WRITER@@", kernel_pmu_writer().replace("%", "%%")) + HARNESS[b:])
                % (kernel_switches(HEAD_PATCH), hw))
    exe = os.path.join(tmp, "head-writer")
    p = subprocess.run([cc, "-std=gnu11", "-Wall", "-Werror", "-Wno-unused", "-o", exe, src], capture_output=True, text=True)
    check(p.returncode == 0, "s2rhd's PMU writer and crumb writer compile in user space", p.stderr)
    if p.returncode:
        return

    def written(*args):
        """The seven bytes 0x6008..0x600e and the number of PMU writes."""
        o = subprocess.run([exe, *args], capture_output=True, text=True, check=True).stdout.split()
        reason = [int(x[6:], 16) for x in o if x.startswith("oops=r")]
        o = [x for x in o if not x.startswith("oops=")]
        return reason + [int(x, 16) for x in o[:6]], int(o[6])

    def hrow(seven, restart=False):
        r = [0x00, 0x30, 0x00, 0x30, 0, 0, 0, 0] + list(seven) + [0]
        if restart:
            r[13] = r[14] = 0
        return [f"{x:02x}" for x in r]

    def both(seven, *extra):
        return tool("decode", "--names", names, *hrow(seven))[1], tool("decode", "--names", names, *hrow(seven, True))[1]

    # 300 crumbs: the count's high byte isn't 0, as in any real run
    seven, n = written("f", "299", "d", "0x22", "290400000.smc")
    now, later = both(seven)
    check(seven[1] == 0x22 and seven[2] == 300 & 0xFF and seven[5] == 300 >> 8 and n == 300 * 8,
          "s2rhd: the phase and the count's low byte at 0x6009 and 0x600a, the count's high byte at 0x600d, eight writes a record", (seven, n))
    check("crumb 300 of that boot" in now and "device: 290400000.smc\n" in now and "lost in a restart" not in now,
          "s2rhd: a record read in the boot that wrote it: the whole count, the device", now)
    check("lost in a restart" in later and "number ends in 0x2c" in later and "device: 290400000.smc\n" in later
          and "phase 0x22: the suspend, suspend phase, of the sleep after the dark wake" in later and "one of" not in later,
          "s2rhd: the same record after a restart still names the phase and the device by its whole crc16", later)
    check("0x6008 reads 0xa0, which is two things" in now and "no wake's reason" in now and "bit 32" in now,
          "s2rhd: 0xa0 at 0x6008 is read as the loader's old mark or as a full wake with bit 32 alone, not as one of them", now)
    seven, n = written("l", "1", "q", "R", str(1 << 32))
    check(seven[0] == 0xA0 and n == 1, "s2rhd: a full wake with bit 32 alone does write 0xa0", (seven, n))
    # Pullfrog on #165: a record's replacement that the PMU stops answering for leaves the phase 0 over a mix of two
    # records; a panic's one byte mustn't put a phase back over it.
    for deaf in range(2, 7):
        seven, n = written("f", "299", "d", "0x13", "soc", "n", str(deaf), "d", "0x22", "290400000.smc", "n", "-1", "p")
        now, later = both(seven)
        check(seven[1] == 0 and n == 300 * 8 + deaf and "not a whole record" in now and "not a whole record" in later and "device:" not in now + later,
              f"s2rhd: write {deaf} of a record not taken, then a panic: the phase stays 0, and the mix isn't read as a record", (seven, n, later))
    seven, n = written("f", "299", "d", "0x13", "soc", "n", "7", "d", "0x22", "290400000.smc", "n", "-1", "p")
    check(seven[1] == 0x22 and "PANICKED" not in both(seven)[1] and "device: 290400000.smc\n" in both(seven)[1]
          and "suspend phase" in both(seven)[1],
          "s2rhd: the check byte alone not taken, then a panic: the record keeps its own phase, not the one before it with the panic's bit", seven)
    seven, n = written("f", "299", "d", "0x13", "soc", "n", "3", "d", "0x22", "290400000.smc", "n", "-1", "d", "0x22", "rfkill", "p")
    check(seven[1] == 0xA2 and "device: rfkill\n" in both(seven)[1], "s2rhd: a whole record after a torn one takes a panic's bit again", seven)
    for cut in range(0, 9):
        seven, _ = written("f", "299", "d", "0x13", "soc", "c", str(cut), "d", "0x22", "290400000.smc")
        now, later = both(seven)
        if cut < 2:
            # The first write zeroes the check byte, which a restart takes anyway: the record before is still all there.
            check("device: soc\n" in now and "device: soc\n" in later and "290400000.smc" not in now + later,
                  f"s2rhd: a reset after {cut} of a record's eight writes leaves the one before it", now + later)
        elif cut < 7:
            check("not a whole record" in now and "not a whole record" in later and "device:" not in now + later,
                  f"s2rhd: a reset after {cut} of a record's eight writes: cut short in the same boot and after a restart, no device named", now + later)
        elif cut == 7:
            check("device: 290400000.smc\n" in now and "one record's either way" in now and "device: 290400000.smc\n" in later,
                  "s2rhd: a reset before the check byte alone: the first byte is there, and the bytes it stands for are the new record's", now + later)
        else:
            check("device: 290400000.smc\n" in now and "last byte" not in now, "s2rhd: all eight writes: whole", now)
    for deaf in range(0, 8):
        seven, n = written("f", "299", "d", "0x13", "soc", "n", str(deaf), "d", "0x22", "290400000.smc")
        now, later = both(seven)
        check(n == 300 * 8 + deaf and ("device: soc\n" in later and "290400000.smc" not in now + later if deaf < 2 else "not a whole record" in later and "device:" not in later)
              if deaf < 7 else n == 300 * 8 + 7 and "device: 290400000.smc\n" in later,
              f"s2rhd: write {deaf} of a record not taken by the PMU: nothing is sent after it, and no other record's device is named", (n, now, later))
    seven, n = written("f", "299", "b", "d", "0x22", "290400000.smc")
    check(n == 299 * 8 and "device: filler" not in both(seven)[0] and seven[1] == 0x13, "s2rhd: with the controller busy nothing of a record is written", (seven, n))
    seven, _ = written("f", "299", "d", "0x22", "290400000.smc", "p")
    now, later = both(seven)
    check(seven[1] == 0xA2 and "PANICKED" in now and "PANICKED" in later and "device: 290400000.smc\n" in later,
          "s2rhd: a panic sets bit 7 of the first byte, and the record still reads after a restart", (seven, later))
    seven, _ = written("f", "299", "s", "0x20", "3", "0")
    check("re-entry 3" in both(seven)[1], "s2rhd: a step's first value outlasts a restart", both(seven)[1])
    seven, _ = written("f", "299", "y", "s", "0x2f", "16", "1", "e")
    now, later = both(seven)
    check("result -16; its wake was dark" in now and "result -16; its wake was dark" in later and "dry run" in later,
          "s2rhd: a traced sleep's result and whether its wake was dark outlast a restart", now + later)
    # detail records: the value a restart takes is the one the patch puts second
    text = open(HEAD_PATCH).read()
    check(text.count("pm_dark_detail(refuse ? 0x33 : 0x31, -ret, c->state,\n+\t\t\t       c->answered ? c->reply_result : other,") == 1
          and text.count("pm_dark_detail(0x32, -c->gate_ret, 0,") == 1
          and text.index("pm_dark_detail(refuse ? 0x33 : 0x31,") < text.index('panic("SEP SLEEP failed after send') and
          text.index("pm_dark_detail(0x32,") < text.index('panic("SEP SLEEP did not gate after send'),
          "s2rhd's patch writes 0x31 and 0x32 before the enclave's two panics, the power word second in 0x31, where a restart takes it")
    seven, _ = written("l", "0", "D", "0x31", "110", "0xf4", "0xff", "4", "p")
    now, later = both(seven)
    check("error -110 (ETIMEDOUT)" in now and "0xff: none came" in now and "the wait for the answer ran out" in now and "ends in 0xf4" in now
          and "error -110 (ETIMEDOUT)" in later and "0xff: none came" in later and "the wait for the answer ran out" in later
          and "power word's low byte was lost in the restart" in later and "PANICKED" in later,
          "s2rhd: 0x31 keeps the error, the reply's result and the flags through a restart, and loses the power word", now + later)
    # the layout of 12-07: the flags' bit 7, and with no answer an endpoint in the result's place
    flags = text[text.index("pm_dark_detail(refuse ? 0x33 : 0x31,"):text.index('panic("SEP SLEEP failed after send')]
    check(all(w in flags for w in ("apple_mbox_send_empty(c->mbox) ? 8 : 0", "c->dbg_before ? 0x10 : 0", "c->dbg_after ? 0x20 : 0",
                                   "c->dbg_before + c->dbg_after > 1 ? 0x40 : 0", "| 0x80)")),
          "s2rhd's patch of 12-07 puts the mailbox's state and the enclave's other messages in 0x31's flags")
    seven, _ = written("l", "0", "D", "0x31", "110", "0xf4", "0x13", "0x9c", "p")
    later = both(seven)[1]
    check("error -110 (ETIMEDOUT)" in later and "HAD READ everything" in later and "one message that isn't the answer, before the request" in later
          and "endpoint 0x13 (xarm" in later and "no answer" in later and "0xff: none came" not in later,
          "s2rhd, 12-07: 0x31 with the request read and an xART message that waited before it", later)
    seven, _ = written("l", "0", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check("had NOT read the request" in later and "sent nothing else" in later and "endpoint" not in later,
          "s2rhd, 12-07: 0x31 with the request unread and nothing else from the enclave", later)
    seven, _ = written("l", "0", "D", "0x31", "110", "0xf4", "0x00", "0xec", "p")
    later = both(seven)[1]
    check("more than one message" in later and "after the request" in later and "before the request" not in later and "endpoint 0x00 (control)" in later,
          "s2rhd, 12-07: 0x31 with several messages after the request, the first on the control endpoint", later)
    seven, _ = written("l", "0", "D", "0x31", "121", "0x0f", "3", "0x89", "p")
    later = both(seven)[1]
    check("error -121" in later and "the reply's result reads 0x03" in later and "the enclave answered" in later and "sent nothing else" in later,
          "s2rhd, 12-07: 0x31 with an answer that reports an error keeps the result", later)
    seven, _ = written("l", "0", "D", "0x31", "121", "0x0f", "0x13", "0x99", "p")
    later = both(seven)[1]
    check("the reply's result reads 0x13" in later and "one message that isn't the answer, before the request" in later
          and "endpoint isn't kept" in later and "endpoint 0x13" not in later,
          "s2rhd, 12-07: with an answer the third value is its result, never read as an endpoint", later)
    seven, _ = written("l", "0", "D", "0x31", "112", "0x02", "0xff", "0x86", "p")
    later = both(seven)[1]
    check("mailbox wasn't read" in later and "had NOT read" not in later and "DEV_DISABLE" in later,
          "s2rhd, 12-07: with DEV_DISABLE the mailbox isn't read, and the decoder doesn't say the request was unread", later)
    check("up && apple_mbox_send_empty(c->mbox) ? 8 : 0" in flags and
          text.count("bool up = !(c->state & SEP_PS_DEV_DISABLE) && FIELD_GET(SEP_PS_ACTUAL, c->state);") == 1,
          "s2rhd's patch of 12-07 reads the mailbox for that bit only with the enclave's domain reading on")
    # the stamp of 12-07's afternoon: beside an untraced detail record, the attempt and three bits of its writer's
    seven, _ = written("l", "0", "A", "9", "X", "0x30", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x39 and "sleep attempt 9 of its boot" in later and "EMPTY just ahead of the request" in later
          and "first read empty within the head's 5 s" in later and "A detail record has no count" not in later and "had NOT read the request" in later,
          "s2rhd, the stamp: an untraced 0x31 has the attempt and its bits at 0x6008, and the decoder says whose record it is", (seven, later))
    seven, _ = written("l", "0", "A", "0x1a", "X", "0xcf", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x4A and "sleep attempt 10 of its boot" in later and "later than the head's 5 s" in later and "NOT empty" in later,
          "s2rhd, the stamp: the attempt counts mod 16, the writer's bits are 0x70 at most, bit 7 stays clear", (seven, later))
    seven, _ = written("l", "0", "A", "3", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x03 and "NOT empty: something sent earlier was still unread" in later and "never read empty in the 35 s" in later,
          "s2rhd, the stamp: without the writer's bits the inbox wasn't empty before and never read empty", (seven, later))
    seven, _ = written("l", "2", "A", "9", "X", "0x30", "R", "0x40000000000", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] & 0x80 and "sleep attempt" not in later and "A detail record has no count" in later,
          "s2rhd, the stamp: after a wake whose reason a trace kept, 0x6008 stays that reason and the decoder says the record has no count", (seven, later))
    seven, _ = written("l", "2", "R", "0x40000000000", "l", "0", "A", "9", "X", "0x30", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x39 and "sleep attempt 9 of its boot" in later,
          "s2rhd, the stamp: with the level back at 0 a failure's stamp goes over a reason an earlier traced wake left (no wake renews it there)", (seven, later))
    seven, _ = written("l", "2", "A", "1", "X", "0x10", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x11 and "sleep attempt 1 of its boot" in later,
          "s2rhd, the stamp: a traced record before any wake of its boot is stamped too, so an earlier boot's stamp doesn't stay beside it", (seven, later))
    seven, _ = written("l", "0", "D", "0x31", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[0] == 0x00 and "before its boot's first sleep got to the platform's .prepare" in later and "unless the row saved before the run" in later,
          "s2rhd, the stamp: attempt 0 is said as what it is, and a stamp equal to the notes' count isn't called proof", (seven, later))
    seven, _ = written("l", "0", "A", "9", "n", "0", "D", "0x31", "110", "0xf4", "0xff", "0x84")
    check(seven[0] == 0xA0, "s2rhd, the stamp: a record the PMU didn't take gets no stamp", seven)
    stamp = text[text.index("+static u8 sleep_dark_attempt, sleep_dark_extra_bits;"):text.index("+static bool apple_sleep_dark_crumb(") + 2000]
    check(stamp.count("if (ok && atomic && (READ_ONCE(pm_dark_level) < 1 || !READ_ONCE(sleep_dark_reason_kept)))") == 1
          and text.count("+\tif (apple_sleep_dark_put(s, -1, 0x80 | (pm_dark_wake() ? 0x40 : 0) | code))\n+\t\tWRITE_ONCE(sleep_dark_reason_kept, true);") == 1
          and "apple_sleep_dark_put(s, -1, (READ_ONCE(sleep_dark_attempt) & 0x0f) |" in stamp
          and "WRITE_ONCE(sleep_dark_extra_bits, bits & 0x70);" in stamp
          and text.count("+\tWRITE_ONCE(sleep_dark_attempt, attempts);") == 1,
          "s2rhd's patch writes the stamp only after a whole detail record, and while a trace is on never over a wake's reason of the same boot; from the notes' count, bit 7 never set")
    wait = text[text.index("+\tdbg_t0 = __arch_counter_get_cntvct();"):text.index('panic("SEP SLEEP failed after send')]
    check(text.count("+#define SEP_PM_ANSWER_US\t(35000 * USEC_PER_MSEC)") == 1
          and "c->answer_us < SEP_PM_ANSWER_US) {" in wait and "c->answer_us >= SEP_PM_ANSWER_US ? 4 : 0" in wait
          and wait.index("!sep_ps_down(c->state = readl(c->ps))") < wait.index("apple_mbox_send_empty(c->mbox)) {\n+\t\t\tc->dbg_read_us")
          < wait.index("ret = apple_mbox_poll_one(c->mbox);")
          and "c->dbg_read_at < SEP_PM_TIMEOUT_US ? 0x20 : 0x40" in wait
          and wait.index("apple_sleep_dark_extra(") < wait.index("pm_dark_detail(refuse ? 0x33 : 0x31,"),
          "s2rhd's patch waits 35 s for the enclave's answer, reads the outbox only under the wait's own condition, and "
          "leaves the stamp's bits before the record")
    # The fourth form: a request never read is a refusal with a record of its own, not the head's panic.
    refusal = wait[wait.index("+\t\tbool refuse = "):]
    check("bool refuse = ret == -ETIMEDOUT && !c->answered && up && c->dbg_read_us == ~0ULL &&\n"
          "+\t\t\t      c->answer_us >= SEP_PM_ANSWER_US && !apple_mbox_send_empty(c->mbox);" in refusal
          and refusal.index("pm_dark_detail(refuse ? 0x33 : 0x31,") < refusal.index("if (refuse) {")
          < refusal.index("apple_sleep_dark_extra(0);") < refusal.index("c->sent = false;")
          < refusal.index("WRITE_ONCE(sep_dbg_refused, true);") < refusal.index("apple_dart_sleep_restore(c->dart);")
          < refusal.index("return ret;")
          and text.count('panic("SEP SLEEP failed after send') == 1,
          "s2rhd's fourth form refuses only a request never read in the whole wait with the domain on, writes 0x33 for it, "
          "clears the stamp's bits, and still panics for every other failure after the send")
    check(text.count("+\tif (READ_ONCE(sep_dbg_refused)) {") == 1
          and text.index("WRITE_ONCE(sep_dbg_refused, true);") < text.index("+\tif (READ_ONCE(sep_dbg_refused)) {")
          < text.index("+\t\treturn -EBUSY;", text.index("+\tif (READ_ONCE(sep_dbg_refused)) {")),
          "s2rhd's fourth form stages no second request in a boot after such a refusal")
    guard = text[text.index("+static int sep_dbg_outbox("):text.index("+static u32 sep_dbg_dump(")]
    check("if ((state & SEP_PS_DEV_DISABLE) || !FIELD_GET(SEP_PS_ACTUAL, state))\n+\t\treturn -1;" in guard
          and text.count("sep_dbg_outbox(") == 3 and "apple_mbox_send_empty(sep_dbg_mbox)" not in text,
          "s2rhd's fourth form reads the mailbox after the refusal only while the enclave's power word reads on")
    fix = text[text.index("+static int __init sleep_dbg_sep_gpio_init(void)"):text.index("+postcore_initcall(sleep_dbg_sep_gpio_init);")]
    check('if (!sleep_dbg_sep_gpio || !of_machine_is_compatible("apple,t6000"))\n+\t\treturn 0;' in fix
          and "len != sizeof(__be32)" in fix and "val[0] = old[0];" in fix
          and "val[1] = cpu_to_be32(gpio->phandle);" in fix and "of_update_property(sep, new)" in fix
          and "writel" not in fix and "regmap" not in fix,
          "s2rhd's fifth form adds the gpio domain to the enclave's node only on T6000, only to a one-domain node, "
          "keeps the node's own domain first, and writes no register")
    seven, _ = written("l", "0", "A", "1", "X", "0x10", "D", "0x33", "110", "0xf4", "0xff", "0x84")
    now, later = both(seven)
    check(seven[0] == 0x11 and seven[1] == 0x33 and "detail 0x33: the enclave NEVER READ its sleep request and the sleep was REFUSED" in later
          and "no panic mark (bit 7 of the first byte), as it should be" in later and "PANICKED after this record" not in later
          and "After a 0x33 the system resumed" in later and "never read empty in the 35 s" in later,
          "s2rhd, the fourth form: a refusal's record reads as one, with its stamp, and isn't called a panic", (seven, later))
    seven, _ = written("l", "0", "A", "1", "X", "0x10", "D", "0x33", "110", "0xf4", "0xff", "0x84", "p")
    later = both(seven)[1]
    check(seven[1] == 0xB3 and "the kernel panicked LATER in that boot" in later and "not at the enclave's request" in later
          and "as the record says it was about to" not in later,
          "s2rhd, the fourth form: a panic after a refusal marks the record and is read as a later one", (seven, later))
    seven, _ = written("l", "0", "D", "0x32", "110", "0", "2", "0x0f", "p")
    now, later = both(seven)
    check("did NOT power-gate, error -110" in later and "DEV_DISABLE" in later and "ends in 0x0f" in later, "s2rhd: 0x32 loses nothing in a restart", later)
    msg = "Apple committed display stop failed: -5"
    seven, _ = written("l", "0", "S", "P", msg)
    now, later = both(seven)
    check(repr(msg) in now and "starts with 'A'" in now and repr(msg) in later and "first character was lost in the restart" in later,
          "s2rhd: a panic's message is found by its crc16 and length after a restart, without its first character", now + later)
    # the wake's reason
    for record, level, dark, want, words in (
            (0, 1, "q", 0x80 | 63, "found a full one by the SMC's driver; no bit of the SMC's wake record was set"),
            (1 << 42, 1, "", 0x80 | 0x40 | 42, "found DARK by the SMC's driver; the SMC's wake record had bit 42 alone: USB-C_plug"),
            (1 << 8, 2, "q", 0x80 | 8, "found a full one by the SMC's driver; the SMC's wake record had bit 8 alone: lid"),
            (1 << 48, 1, "q", 0x80 | 48, "bit 48 alone: rtc"),
            (1 << 33, 1, "", 0x80 | 0x40 | 33, "bit 33 alone, which has no name here"),
            ((1 << 42) | (1 << 8), 1, "", 0x80 | 0x40 | 62, "more than one bit"),
            (1 << 60, 1, "q", 0x80 | 60, "bit 60 alone, which has no name here"),
            (1 << 61, 1, "q", 0x80 | 62, "or one above bit 60"),
            (1 << 63, 1, "q", 0x80 | 62, "or one above bit 60")):
        seven, n = written("l", str(level), *([dark] if dark else []), "R", str(record))
        out = tool("decode", *hrow(seven, True))[1]
        check(seven[0] == want and n == 1 and words in out and "no crumbs" in out,
              f"s2rhd: a wake record of {record:#x}, {'dark' if not dark else 'not dark'}: {want:#04x} at 0x6008, one write, and read as such", (seven, n, out))
    seven, n = written("l", "0", "R", str(1 << 42))
    check(seven[0] == 0xA0 and n == 0, "s2rhd: at level 0 no reason is written", (seven, n))
    seven, n = written("l", "1", "U")
    out = tool("decode", *hrow(seven, True))[1]
    check(seven[0] == 0x80 | 0x40 | 61 and n == 1 and "wake record wasn't read" in out,
          "s2rhd: a wake whose SMC record wasn't read replaces the byte and says so, not an earlier wake's reason", (seven, out))
    # The adversarial review of #165: the head drops a wake's dark flag again when another wakeup is pending.
    seven, n = written("l", "1", "R", str(1 << 42), "q", "d", "0x13", "soc", "s", "0x2f", "0", "0", "e", "d", "0x13", "rfkill")
    now, later = both(seven)
    check(seven[0] == 0xEA and n == 1 + 2 * 8 and "found DARK" in later and "USB-C_plug" in later
          and "phase 0x2f: a traced sleep was over, result 0; its wake was a full one" in later,
          "s2rhd: a wake found dark and then not: traced to its end, the 0x2f record says a full one, and nothing after it", (seven, n, later))
    seven, n = written("l", "1", "q", "R", str(1 << 42), "d", "0x13", "soc")
    check(seven[0] == 0x80 | 42 and n == 1, "s2rhd: a wake that wasn't found dark starts no trace", (seven, n))
    seven, n = written("l", "0", "R", str(1 << 42), "q", "d", "0x13", "soc")
    check(n == 0, "s2rhd: at level 0 a dark wake's reason holds no trace either", (seven, n))
    seven, n = written("l", "1", "b", "R", str(1 << 42))
    check(seven[0] == 0xA0 and n == 0, "s2rhd: with the controller busy no reason is written", (seven, n))
    seven, n = written("f", "299", "d", "0x22", "290400000.smc", "R", str(1 << 42))
    check(seven[0] == 0xEA and "device: 290400000.smc\n" in both(seven)[1] and "USB-C_plug" in both(seven)[1],
          "s2rhd: the reason and the record don't touch each other's bytes", seven)
    stuck_checks(tmp, written, hrow)
    phase_checks(tmp, exe, written, hrow, text)
    check("static const u8 sleep_dark_at[PMU_DARK_BYTES] = { 0, 1, 4, 2, 3, 5 };" in text and "#define PMU_DARK_BASE\t\t0x6009" in text
          and "apple_sleep_dark_put(s, -1, 0x80 | (pm_dark_wake() ? 0x40 : 0) | code))" in text,
          "s2rhd's patch has the record at 0x6009 with +2 and +5 in the two bytes a restart takes, and the reason one byte before it")


def phase_checks(tmp, exe, written, hrow, text):
    """s2rhd's sixth form: a device phase that never ends, with a task in one of the PM core's own waits or a callback
    that hasn't returned (0x3f), or neither (0x30)."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("dark_crumbs", TOOL)
    dc = importlib.util.module_from_spec(importlib.util.spec_from_loader("dark_crumbs", loader))
    loader.exec_module(dc)
    crc = lambda name: dc.crc16(name.encode())
    devs = ["1303000000.phy", "289c00000.dcp", "port3", "0-003b", "soc"]
    names = os.path.join(tmp, "phase-names.txt")
    with open(names, "w") as f:
        f.write("\n".join(devs) + "\n")
    syms = os.path.join(tmp, "phase-syms.txt")
    with open(syms, "w") as f:
        f.write("async_synchronize_full_domain\natcphy_resume_noirq\ndevice_resume\n")

    def rec(code, a, b):
        return [code | 0x80, a & 0xFF, b & 0xFF, b >> 8, a >> 8, dc.check_byte([code, a & 0xFF, a >> 8, b & 0xFF, b >> 8])]

    def both(seven):
        return (tool("decode", "--names", names, "--syms", syms, *hrow(seven))[1],
                tool("decode", "--names", names, "--syms", syms, *hrow(seven, True))[1])

    def flags(*args):
        return [x for x in subprocess.run([exe, *args], capture_output=True, text=True, check=True).stdout.split() if x.startswith("oops=")]

    sched = ["__switch_to", "sched:__schedule", "sched:schedule", "sched:schedule_timeout", "sched:wait_for_completion"]
    up = lambda *frames: ("K", str(len(frames)), *frames)
    main = ("j", "7000", *up(*sched, "device_resume", "dpm_resume"))    # the phase's 70 s pass, and its timer comes
    sleep = ("l", "0", "S", "h", "0")       # an untraced "mem" sleep, a device phase begun, its task asleep
    # a chain: task 1 resumes the dcp and waits on its supplier the PHY; task 2 resumes the PHY and waits on a device
    # that came during the sleep, whose completion nobody signals
    seven, n = written(*sleep, "t", "1", "B", "289c00000.dcp", "w", "1303000000.phy", "j", "5",
                       "t", "2", "B", "1303000000.phy", "w", "port3-partner", "t", "0", *main, "p")
    now, later = both(seven)
    check(seven[1:] == rec(0x3F, crc("1303000000.phy"), crc("port3-partner")),
          "sixth form: of a chain of waits the record is the one at its end: 0x3f, the device the wait is for (its crc's "
          "high byte at 0x600d), the device waited on whole, the panic's bit", [f"{x:02x}" for x in seven])
    check("detail 0x3f" in now and "hadn't come: its name has crc16 %#06x; none of the 5 names" % crc("port3-partner") in now
          and "The device the wait was for (the one being suspended or resumed): 1303000000.phy\n" in now
          and "is one reading; a names file of another boot, or an incomplete one, reads the same" in now
          and "either is still in its own callback" in now and "PANICKED" in now,
          "sixth form: the 0x3f record read in its boot names the waiter, and gives a name the list lacks its readings", now)
    check("detail 0x3f" in later and "none of the 5 names" in later and "one of 1303000000.phy\n" in later,
          "sixth form: after a restart the 0x3f record still has the waited-on device's whole crc16", later)
    # the same with the device in the names file
    seven, n = written(*sleep, "t", "1", "B", "289c00000.dcp", "w", "1303000000.phy", "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("289c00000.dcp"), crc("1303000000.phy"))
          and "hadn't come: 1303000000.phy\n" in both(seven)[1],
          "sixth form: a single wait is recorded, and a restart leaves the waited-on device named", both(seven)[1])
    # two chains' ends: the older one
    seven, n = written(*sleep, "t", "1", "B", "soc", "w", "port3", "j", "5", "t", "2", "B", "0-003b", "w", "289c00000.dcp",
                       "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("soc"), crc("port3")), "sixth form: of two waits that hold, the older is recorded", seven)
    # a callback that hasn't returned, and no wait: its device, twice
    seven, n = written(*sleep, "t", "1", "G", "1303000000.phy", "j", "5", "t", "2", "G", "soc", "t", "3", "G", "port3", "g",
                       "t", "0", *main, "p")
    now, later = both(seven)
    check(seven[1:] == rec(0x3F, crc("1303000000.phy"), crc("1303000000.phy")),
          "sixth form: with no wait and callbacks that haven't returned, the record is 0x3f with the oldest one's device "
          "in both places", [f"{x:02x}" for x in seven])
    check("a callback hadn't returned: the oldest such is that of 1303000000.phy\n" in now and "1 time in 256" not in now
          and "a callback hadn't returned: the oldest such is that of 1303000000.phy\n" in later and "1 time in 256" in later,
          "sixth form: that record names the device whole in its boot and after a restart, where it says what it rests on", later)
    check("a wait for this device with nobody noted as its waiter" in later and "either way this is the device that held the phase" in later,
          "sixth form: where that device's crc16 ends in 0x00 (11:29's PHY), a restart leaves a wait for it with nobody "
          "noted reading the same, and the decoder says so", later)
    s2, n = written(*sleep, "t", "1", "w", "1303000000.phy", "t", "0", *main, "p")
    s3, n = written(*sleep, "t", "1", "G", "289c00000.dcp", "t", "0", *main, "p")
    check(hrow(s2, True) == hrow(seven, True) and hrow(s2) != hrow(seven)
          and "1 time in 256" in both(s3)[1] and "nobody noted as its waiter" not in both(s3)[1],
          "sixth form: those two records are the same row after a restart and differ in their boot; a device whose "
          "crc16 doesn't end in 0x00 has no such second reading", (hrow(s2, True), hrow(seven, True)))
    seven, n = written(*sleep, "t", "1", "G", "1303000000.phy", "t", "2", "B", "289c00000.dcp", "w", "1303000000.phy",
                       "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("289c00000.dcp"), crc("1303000000.phy")),
          "sixth form: a wait for the device whose callback hasn't returned is the record, not the callback alone", seven)
    # neither a wait that holds nor a callback under way
    for case, args in (("ended", ("t", "1", "B", "soc", "w", "port3", "w", "-")),
                       ("left", ("t", "1", "B", "soc", "w", "port3", "B", "-")),
                       ("another sleep state", ()),):
        pre = sleep if case != "another sleep state" else ("l", "0", "t", "1", "B", "soc", "w", "port3", "G", "soc", "S", "h", "0")
        seven, n = written(*pre, *args, "t", "1", "G", "289c00000.dcp", "g", "t", "0", "j", "7000",
                           *up(*sched, "async_synchronize_full_domain", "dpm_resume_noirq"), "p")
        now, later = both(seven)
        check(seven[1:] == rec(0x30, crc("289c00000.dcp"), crc("async_synchronize_full_domain")),
              f"sixth form: with no wait that holds ({case}) and no callback under way the record is 0x30: the last "
              "callback started in the phase and where the suspending task waits", [f"{x:02x}" for x in seven])
        check("detail 0x30" in later and "waits in async_synchronize_full_domain (crc16" in later
              and "one of 289c00000.dcp" in later and "which had returned" in later and "detail 0x30" in now
              and "which had returned, was that of a device whose name has crc16 %#06x: 289c00000.dcp" % crc("289c00000.dcp") not in later,
              f"sixth form: the 0x30 record ({case}) names the function, and the device to its low byte after a restart", later)
    # 11:29's device has a crc16 that ends in 0x00, which after a restart reads like "none started"
    seven, n = written(*sleep, "t", "1", "G", "1303000000.phy", "g", "t", "0", *main, "p")
    check(crc("1303000000.phy") & 0xFF == 0 and "No device callback had started in that phase (or the last one's name has a "
          "crc16 that ends in 0x00: its name has a crc16 that ends in 0x00 (its high byte was lost in the restart): one of "
          "1303000000.phy).\n" in both(seven)[1] and "which had returned, was that of a device whose name has crc16 0x0a00: "
          "1303000000.phy" not in both(seven)[1] and "was that of a device whose 1303000000.phy" in both(seven)[0],
          "sixth form: a last callback whose device's crc16 ends in 0x00 is read both ways after a restart", both(seven))
    # a wait outside the core's four has no device it is for
    seven, n = written(*sleep, "t", "1", "w", "port3", "t", "0", *main, "p")
    now, later = both(seven)
    check(seven[1:] == rec(0x3F, 0, crc("port3")) and "none noted (a wait outside the core's four, device_pm" in now
          and "none noted (a wait outside the core's four), or its name has a crc16 that ends in 0x00" in later,
          "sixth form: a wait with nobody named as its waiter is recorded with zeros there, and read so after a restart too", later)
    seven, n = written(*sleep, "t", "1", "w", "port3", "w", "-", "G", "soc", "g", "t", "0", *main, "p")
    check(seven[1:3] == [0x30 | 0x80, crc("soc") & 0xFF], "sixth form: such a wait's slot is given back when it ends", seven)
    # the suspending task running, and nothing started in this phase (what an earlier phase started doesn't count)
    seven, n = written("l", "0", "S", "t", "1", "G", "soc", "g", "t", "0", "h", "1", "j", "7000", "K", "2", "device_resume", "dpm_resume", "p")
    now, later = both(seven)
    check(seven[1:] == rec(0x30, 0, 0) and "The suspending task wasn't waiting: it runs" in now
          and "No device callback had started in that phase.\n" in now and "waits in" not in now
          and "or the last one's name has a crc16 that ends in 0x00" in later,
          "sixth form: a suspending task that isn't waiting is said to run, and a phase with no callback yet has none", now)
    # only the first cause counts: after the watchdog's record the phase's timer leaves record and panic to it
    args = ("l", "0", "S", "h", "0", "T", "soc", "0", str(len(sched) + 1), *sched, "device_resume", "t", "1", "B", "soc", "w", "port3",
            "t", "0", *main)
    seven, n = written(*args, "p")
    check(seven[1] == 0x38 | 0x80 and "oops=panicked0:1:0" in flags(*args),
          "sixth form: after the watchdog's record the phase's timer neither replaces it nor panics itself", seven)
    f = flags("l", "0", "S", "h", "0", *main)
    check(f[0] == "oops=panicked1:1:0", "sixth form: the phase's time up is a panic", f)
    # a callback that stands (under way for half the phase's time) goes before a wait that isn't for its device
    seven, n = written(*sleep, "t", "1", "G", "soc", "t", "2", "B", "289c00000.dcp", "w", "1303000000.phy", "t", "0", *main, "p")
    out = both(seven)[0]
    check(seven[1:] == rec(0x3F, crc("soc"), crc("soc")) and "the oldest such is that of soc\n" in out
          and "No task was in one of the PM core's own waits for that device. Whether tasks waited for other devices the "
              "record doesn't say" in out and "no task was in one of the PM core's own waits for a device" not in out,
          "sixth form: a callback that stands is the record, not a wait for another device behind it, and the decoder "
          "leaves such waits open", out)
    # the callback's age is the second clock's: jiffies that jump don't make a young callback one that stands
    args = (*sleep, "t", "2", "B", "289c00000.dcp", "w", "1303000000.phy", "j", "6000", "t", "1", "G", "soc", "t", "0",
            "J", "7000", *up("device_resume"), "j", "1000", *up(*sched, "device_resume", "dpm_resume"))
    seven, n = written(*args, "p")
    check(seven[1:] == rec(0x3F, crc("289c00000.dcp"), crc("1303000000.phy")) and flags(*args)[0] == "oops=early",
          "sixth form: after a jump of jiffies and the timer's early coming, a callback 10 s old still leaves the record "
          "to the wait", [f"{x:02x}" for x in seven])
    seven, n = written(*sleep, "t", "1", "G", "soc", "t", "2", "B", "289c00000.dcp", "w", "1303000000.phy", "j", "5",
                       "t", "3", "B", "port3", "w", "soc", "j", "5", "t", "4", "B", "0-003b", "w", "soc", "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("port3"), crc("soc")), "sixth form: with waits for the standing callback's device, the "
          "oldest of them is the record", [f"{x:02x}" for x in seven])
    seven, n = written(*sleep, "t", "2", "B", "289c00000.dcp", "w", "1303000000.phy", "j", "6000", "t", "1", "G", "soc", "t", "0",
                       "j", "1000", *up(*sched, "device_resume", "dpm_resume"), "p")
    check(seven[1:] == rec(0x3F, crc("289c00000.dcp"), crc("1303000000.phy")), "sixth form: a callback under way for less than "
          "half the phase's time leaves the record to the wait", [f"{x:02x}" for x in seven])
    # the stamp carries the phase
    for no in (1, 4, 6):
        seven, n = written("l", "0", "S", "z", str(no), "h", "0", "t", "1", "G", "soc", "t", "0", *main, "p")
        out = both(seven)[1]
        check(seven[0] == no << 4 and ("the phase that didn't end: %d, " % no) in out,
              f"sixth form: the stamp's bits 4-6 say the phase ({no}), and the decoder names it", out[-600:])
    # jiffies that jump are no panic: the second clock says the phase hasn't had its time
    args = ("l", "0", "S", "h", "0", "t", "1", "B", "soc", "w", "port3", "t", "0", "j", "300", "J", "7000", *up(*sched, "device_resume"))
    f = flags(*args)
    seven, n = written(*args, "p")
    check(f[:2] == ["oops=early", "oops=panicked0:2:6701"] and seven[1] & 0x7F not in (0x3F, 0x30),
          "sixth form: a timer that comes before the phase had its time by the second clock says so, is started again for "
          "what is left, and leaves no record and no panic", (f, seven))
    f = flags("l", "0", "S", "h", "0", *(("J", "7000", *up("device_resume")) * 9), *main)
    ks = [x for x in f if x.startswith("oops=panicked")]
    check(f.count("oops=early") == 9 and ks[:8] == ["oops=panicked0:2:7001"] * 8 and ks[8] == "oops=panicked0:2:1"
          and ks[9].startswith("oops=panicked1:"),
          "sixth form: it is started again eight times and then left off, and a phase that then has its time still panics", f)
    f = flags("S", "k", "3", "k", "2", "C", "8", "k", "3", "M", "0", "k", "3", "M", "30", "C", "5", "k", "3")
    check(f[:10] == ["oops=armed11:2,0:7000", "oops=after00", "oops=armed00:2,0:0", "oops=after00", "oops=armed10:2,0:7000", "oops=after00",
                     "oops=armed00:2,0:0", "oops=after00", "oops=armed11:2,5:3000", "oops=after00"],
          "sixth form: a \"mem\" sleep's phase alone has the two timers, 70 s, on the task's CPU and another (one, where "
          "there is no other); pm_dark_phase_secs sets the time and 0 takes them away; the phase's end takes both off", f)
    # The seventh form: a callback that stands and said how far it got (0x71).
    phy = "1303000000.phy"
    seven, n = written(*sleep, "x", "0xff", "0xf0", "t", "1", "G", phy, "m", "0x10", "m", "0x11", "t", "0", *main, "p")
    now, later = both(seven)
    check(seven[1:] == rec(0x71, 0x11 | (crc(phy) & 0xFF) << 8, 0xF0FF) and seven[0] >> 4 == 6,
          "seventh form: a callback that hasn't returned and left a mark is recorded as 0x71 with its last mark, its device's "
          "low byte and the two bytes of ATC3's power words, the phase in the stamp", [f"{x:02x}" for x in seven])
    check("detail 0x71:" in now and "The mark 0x11: at the first register access of the AUX power-down" in now
          and "Bit 7 clear: within the PHY's own resume callback, atcphy_resume() of 1303000000.phy" in now and "a crc16 that ends in 0x00: one of 1303000000.phy." in now
          and "its crc16's low byte was lost in the restart" in later and "The mark 0x11: at the first register access" in later
          and "the phase that didn't end: 6, resume (then complete)" in later,
          "seventh form: the decoder names the mark, the device while its byte is there, and the phase", later)
    check("ATC3_USB (0x2922800e8, the PHY block's own) target 0xf, actual 0xf; ATC3_USB_AON (0x2922800a0) actual 0xf; "
          "ATC3_COMMON (0x28e080300) actual 0x0." in later and "not on: ATC3_COMMON." in later,
          "seventh form: the decoder reads the three power words and says which wasn't on", later)
    seven, n = written(*sleep, "x", "0x0f", "0xff", "t", "1", "G", phy, "m", "0x13", "t", "0", *main, "p")
    later = both(seven)[1]
    check("ATC3_USB (0x2922800e8, the PHY block's own) target 0xf, actual 0x0;" in later
          and "not on: ATC3_USB (ATC3_USB's target was on: its state didn't follow)." in later,
          "seventh form: an ATC3_USB whose state didn't follow its target is said so", later)
    seven, n = written(*sleep, "x", "0xff", "0xff", "t", "1", "G", phy, "m", "0x97", "t", "0", *main, "p")
    later = both(seven)[1]
    check("All three were ON then (0xf)" in later and "The mark 0x97: SLEEP_BIG cleared: in the poll" in later
          and "Bit 7: this was an operation on the PHY that another device's callback asked for" in later,
          "seventh form: three words that read on are said with what that leaves open, and bit 7 of a mark is read", later)
    seven, n = written(*sleep, "x", "0xff", "0xff", "t", "1", "G", phy, "m", "0x17", "t", "2", "B", "289c00000.dcp", "w", phy,
                       "t", "0", *main, "p")
    check(seven[1:] == rec(0x71, 0x17 | (crc(phy) & 0xFF) << 8, 0xFFFF),
          "seventh form: a marked callback that stands goes ahead of the wait for its device", [f"{x:02x}" for x in seven])
    seven, n = written(*sleep, "x", "0xff", "0xff", "t", "3", "m", "0x11", "t", "1", "G", phy, "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc(phy), crc(phy)),
          "seventh form: a mark from a task that runs no callback changes nothing: the unmarked callback's record is 0x3f's",
          [f"{x:02x}" for x in seven])
    seven, n = written(*sleep, "x", "0xff", "0xff", "t", "1", "G", phy, "m", "0x11", "g", "G", "soc", "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("soc"), crc("soc")),
          "seventh form: a task's next callback starts without the mark of the one before", [f"{x:02x}" for x in seven])
    seven, n = written(*sleep, "x", "0xff", "0xff", "t", "1", "G", "soc", "j", "5", "t", "2", "G", phy, "m", "0x11",
                       "t", "0", *main, "p")
    check(seven[1:] == rec(0x3F, crc("soc"), crc("soc")),
          "seventh form: the record is the oldest callback's, and a younger one's mark isn't put on it", [f"{x:02x}" for x in seven])
    # the words not read: a record of its own, so that two zeros aren't taken for three domains off
    seven, n = written(*sleep, "t", "1", "G", phy, "m", "0x11", "t", "0", *main, "p")
    now, later = both(seven)
    zero, n = written(*sleep, "x", "0", "0", "t", "1", "G", phy, "m", "0x11", "t", "0", *main, "p")
    check(seven[1:] == rec(0x72, 0x11 | (crc(phy) & 0xFF) << 8, 0) and zero[1:] == rec(0x71, 0x11 | (crc(phy) & 0xFF) << 8, 0)
          and "detail 0x72:" in later and "ATC3's power words WEREN'T READ" in later and "say nothing about the block's power" in later
          and "not on:" not in later and "The mark 0x11: at the first register access" in later
          and "the phase that didn't end: 6, resume (then complete)" in later
          and "not on: ATC3_USB, ATC3_USB_AON, ATC3_COMMON." in both(zero)[1] and "WEREN'T READ" not in both(zero)[1],
          "seventh form: power words that weren't read make record 0x72, which the decoder doesn't read as domains off; "
          "three words that were read as 0 stay 0x71's", later)
    seven, n = written("l", "0", "t", "1", "G", phy, "m", "0x11", "S", "h", "0", "t", "0", *main, "p")
    check(seven[1:5] != rec(0x71, 0x11 | (crc(phy) & 0xFF) << 8, 0xFFFF)[:4] and (seven[1] & 0x7F) != 0x71,
          "seventh form: a mark outside a \"mem\" sleep isn't kept", [f"{x:02x}" for x in seven])
    sus = added_lines(HEAD_PATCH, "kernel/power/suspend.c")
    check("\treturn (phase & 0x30) == 0x30;\n" in sus and "rec[0] & 0x30 == 0x30" in open(TOOL).read(),
          "seventh form: the kernel's panic notifier and the decoder take 0x70 to 0x7f for detail records too", "")
    atc = added_lines(HEAD_PATCH, "drivers/phy/apple/atc.c")
    check(atc.count("pm_dark_mark(") == 2 and "\tif (atcphy->dark_marks)\n\t\tpm_dark_mark(atcphy->dark_resume ? mark : mark | 0x80);\n" in atc
          and "+\tif (atcphy->dark_marks)\n+\t\tpm_dark_mark(0x01);\n \tguard(mutex)(&atcphy->lock);\n" in text
          and "\tatcphy->dark_marks = !strcmp(dev_name(dev), \"1303000000.phy\");\n" in atc
          and "atcphy->dp_only" not in atc and atc.count("atcphy->dark_marks") == 5
          and atc.count("atcphy->dark_resume = false;") == 2 and atc.count("atcphy->dark_resume = true;") == 1
          and not re.search(r"\b(writel|writeq|set32|clear32|core_set32|core_clear32|mask32|apple_tunable_apply)\(", atc),
          "seventh form: the PHY driver's part adds marks and log lines for the HDMI path's PHY, taken by its name and not by "
          "dp_only (which it isn't: the build of 15:03 wrote no mark), and no register access", "")
    marks = sorted(int(x, 16) for x in re.findall(r"atcphy_dark_mark\(atcphy, (0x[0-9a-f]{2})\);", atc)) + [1]
    check(sorted(marks) == sorted(dc.MARKS) and len(set(marks)) == len(marks) and all(0 < m < 0x80 for m in marks),
          "seventh form: every mark the PHY driver writes is one the decoder names, once each, below 0x80", marks)
    t6k = added_lines(HEAD_PATCH, "drivers/soc/apple/sleep-t6000.h")
    fn = t6k[t6k.index("static void t6000_atc3_words("):t6k.index("static void t6000_atc3_words(") + 400]
    wfn = t6k[t6k.index("bool apple_sleep_dark_words(u8 out[2])"):t6k.index("EXPORT_SYMBOL_GPL(apple_sleep_dark_words);")]
    check("#define T6000_PS_AON_ATC3_USB\t\t0x0e8" in t6k
          and "\tw[0] = readl(s->ps_aon + T6000_PS_AON_ATC3_USB);\n\tw[1] = readl(s->ps_aon + T6000_PS_AON_ATC3_USB_AON);\n"
              "\tw[2] = readl(s->ps + T6000_PS_ATC3_COMMON);\n}" in fn
          and "s->soc->ops != &t6000_sleep_ops || !s->ps_aon || !s->ps)\n\t\treturn false;\n" in wfn
          and wfn.rstrip().endswith("\treturn true;\n}") and "WRITE_ONCE(dark_cause[0], read ? 0x71 : 0x72);" in sus
          and "static inline bool apple_sleep_dark_words(u8 out[2])\n{\n\tout[0] = out[1] = 0;\n\treturn false;\n}\n"
              in added_lines(HEAD_PATCH, "include/linux/soc/apple/sleep.h") and "\tout[0] = w[0];\n\tout[1] = FIELD_GET(PS_ACTUAL, w[1]) << 4 | "
              "FIELD_GET(PS_ACTUAL, w[2]);\n" in wfn
          and not re.search(r"\bwrite[lq]\(", fn[:fn.index("\n}\n")])
          and "write" not in wfn,
          "seventh form: the sleep driver's two readers of ATC3_USB, ATC3_USB_AON and ATC3_COMMON (the wake's sample and "
          "the record's) write none of them", "")
    # The eighth form: ATC3_USB is in the table of always-on words the commit lowers and the wake restores, before
    # the _USB_AON entries (the commit's loop runs forward, the wake's backward), and one latch per sleep skips both
    # of its writes.
    part = re.search(r"^diff --git i/drivers/soc/apple/sleep-t6000\.h .*?(?=^diff --git |\Z)", text, re.S | re.M).group(0)
    # the file as the patch leaves it, where its hunks show it: added and context lines, without the removed ones
    side = "".join(l[1:] + "\n" for l in part.split("\n") if l[:1] in ("+", " ") and not l.startswith("+++"))
    skip = "t6000_aon_commit_off[i].offset == T6000_PS_AON_ATC3_USB"
    check(side.count("\t{ T6000_PS_AON_ATC3_USB,     T6000_PS_WORD(false, 0, PS_FLAGS, 0) },\n"
                     "\t{ T6000_PS_AON_ATC0_USB_AON, T6000_PS_WORD(false, 0, PS_FLAGS, 0) },\n") == 1
          and t6k.count("{ T6000_PS_AON_ATC3_USB,") == 1
          and "static bool sleep_atc3_usb = true;\nmodule_param_named(atc3_usb, sleep_atc3_usb, bool, 0644);\n" in t6k
          and "\tt->aon_atc3_usb = READ_ONCE(sleep_atc3_usb);\n\tfor (i = 0; i < ARRAY_SIZE(t6000_aon_commit_off); i++)\n"
              "\t\tt->aon_saved[i] = readl(" in side
          and "\t\tif (" + skip + " && !t->aon_atc3_usb)\n\t\t\tcontinue;\n\t\twritel(t6000_aon_commit_off[i].value,\n" in side
          # the ninth form: the wake's table loop leaves the entry out whatever the switch says, and the word is
          # written once after t6000_domains_restore() (so after ATC3_COMMON), only for a sleep that lowered it,
          # with the wait's result kept for the log
          and "\t\t\tif (" + skip + ") {\n\t\t\t\tt->atc3_usb_raise = t->aon_atc3_usb;\n\t\t\t\tcontinue;\n\t\t\t}\n"
              "\t\t\twritel(saved & ~(PS_FLAGS | PS_ACTUAL), reg);\n" in side
          and re.search(r"\tt6000_domains_restore\(\);\n(\t[^\n]*\n)*?\tt->atc3_usb_ret = 0;\n\tt->atc3_usb_after = 0;\n"
                        r"\tif \(t->atc3_usb_raise\) \{\n\t\tvoid __iomem \*reg = s->ps_aon \+ T6000_PS_AON_ATC3_USB;\n", side)
          and "\t\tt->atc3_usb_raise = false;\n\t\twritel(saved & ~(PS_FLAGS | PS_ACTUAL), reg);\n"
              "\t\tt->atc3_usb_ret = readl_poll_timeout_atomic(reg, val,\n" in t6k
          and len(re.findall(r"\bwritel\([^;]*;", t6k[t6k.index("\tt->atc3_usb_ret = 0;"):t6k.index("\t\tt->atc3_usb_after = val;")])) == 1
          and t6k.count("sleep_atc3_usb") == 3 and t6k.count("aon_atc3_usb") == 5 and t6k.count("atc3_usb_raise") == 4
          and "ATC3_USB (lowered for this sleep: %d; raised after both parents: wait %d, word %#x)" in t6k
          and "\t\t\t t->aon_atc3_usb, t->atc3_usb_ret, t->atc3_usb_after,\n" in t6k,
          "eighth and ninth forms: ATC3_USB is in the commit's table before the first _USB_AON entry (so before its parent), "
          "the switch is read once at the save and skips the commit's write, and the wake raises the word once, after "
          "both parents, only for a sleep that lowered it", "")
    sus = added_lines(HEAD_PATCH, "kernel/power/suspend.c")
    calls = ["error = dpm_suspend_late(PMSG_SUSPEND);", "error = dpm_suspend_noirq(PMSG_SUSPEND);", "dpm_resume_noirq(PMSG_RESUME);",
             "dpm_resume_early(PMSG_RESUME);", "error = dpm_suspend_start(PMSG_SUSPEND);", "dpm_resume_end(PMSG_RESUME);"]
    whole = re.search(r"^diff --git i/kernel/power/suspend\.c .*?(?=^diff --git |\Z)", text, re.S | re.M).group(0)
    nos = {"error = dpm_suspend_start(PMSG_SUSPEND);": 1, "error = dpm_suspend_late(PMSG_SUSPEND);": 2,
           "error = dpm_suspend_noirq(PMSG_SUSPEND);": 3, "dpm_resume_noirq(PMSG_RESUME);": 4, "dpm_resume_early(PMSG_RESUME);": 5,
           "dpm_resume_end(PMSG_RESUME);": 6}
    check(all(f"+\tdark_phase_begin(state, {nos[c]});\t/* local */\n \t{c}\n+\tdark_phase_end();\n" in whole for c in calls)
          and sus.count("dark_phase_begin(state, ") == 6 and sus.count("dark_phase_end();") == 6,
          "sixth form: each of the six device phases of suspend.c is between the timers' start and their end", "")
    # The hardware watchdog after a wake: T6000_WDT_RESUME_SECS, 90 s from .wake to .end (drivers/soc/apple/sleep-t6000.h
    # at 784a855d). A timer that far out is up to 4.1 s late (the wheel's level at HZ=1000), and a panic takes up to 1 s to
    # stop the other CPUs before its notifier writes.
    m = re.search(r"^#define DARK_PHASE_SECS\t(\d+)$", sus, re.M)
    check(m and 60 + 5 <= int(m.group(1)) <= 90 - 5 - 1 - 10
          and "static unsigned int pm_dark_phase_secs = DARK_PHASE_SECS;\ncore_param(pm_dark_phase_secs, pm_dark_phase_secs, uint, 0644);\n" in sus
          and "if (state != PM_SUSPEND_MEM || !secs || !READ_ONCE(pm_dark_crumb_fn))\n\t\treturn;" in sus
          and "\tu64 ran = sched_clock() - READ_ONCE(dark_phase_t0);\n" in sus
          and sus.index("if (ran + NSEC_PER_SEC < (u64)secs * NSEC_PER_SEC) {") < sus.index("atomic_xchg(&dark_cause_once, 1))\n\t\treturn;\n\traw_spin_lock_irqsave"),
          "sixth form: the phase's time is past the PM core's watchdog's 60 s with the timer wheel's lateness, and 10 s or "
          "more short of the 90 s the hardware watchdog has after a wake; only a \"mem\" sleep with the PMU's writer has it",
          m and m.group(1))
    check(sus.count("\t__TIMER_INITIALIZER(dark_phase_stuck, TIMER_PINNED),\n") == 2
          and "\tadd_timer_on(&dark_phase_timers[0], cpu);\n\tother = cpumask_any_but(cpu_online_mask, cpu);\n"
              "\tif (other < nr_cpu_ids)\n\t\tadd_timer_on(&dark_phase_timers[1], other);\n" in sus,
          "sixth form: the two timers are pinned, to the suspending task's CPU and to another", "")
    md = re.findall(r"^#define (DARK_WAITS|DARK_RUNS)\t(\d+)$", sus, re.M)
    check(len(md) == 2 and all(int(v) >= 256 for _, v in md), "sixth form: 256 waits and 256 callbacks can be noted (the async "
          "workqueue's most workers)", md)
    whole = re.search(r"^diff --git i/drivers/base/power/main\.c .*?(?=^diff --git |\Z)", text, re.S | re.M).group(0)
    check("+\t\tpm_dark_wait_on(dev);\t/* local: which wait, if a phase never ends */\n \t\twait_for_completion(&dev->power.completion);\n"
          "+\t\tpm_dark_wait_on(NULL);\n" in whole
          and "+\tpm_dark_wait_by(dev);\t/* local */\n \tdpm_wait(parent, async);\n \tput_device(parent);\n \n"
              " \tdpm_wait_for_suppliers(dev, async);\n+\tpm_dark_wait_by(NULL);\n" in whole
          and "+\tpm_dark_wait_by(dev);\t/* local */\n \tdpm_wait_for_children(dev, async);\n \tdpm_wait_for_consumers(dev, async);\n"
              "+\tpm_dark_wait_by(NULL);\n" in whole,
          "sixth form: the PM core notes its waits around the completion alone, for a superior and for a subordinate", "")
    check(" \terror = cb(dev);\n+\tpm_dark_ended();\t/* local */\n" in whole
          and "+\tpm_dark_started(dev_name(dev));\t/* local: at any level, for a phase that never ends */\n" in whole
          and "+\t\tpm_dark_started(dev_name(dev));\t/* local */\n \t\tcallback(dev);\n+\t\tpm_dark_ended();\t/* local */\n" in whole
          and "+\t\tpm_dark_started(dev_name(dev));\t/* local */\n \t\tret = callback(dev);\n+\t\tpm_dark_ended();\t/* local */\n" in whole,
          "sixth form: each callback's start and return are noted, prepare's and complete's too", "")


def stuck_checks(tmp, written, hrow):
    """s2rhd's third build: the watchdog's record of a stuck callback (0x38..0x3d) and an oops's (0x37)."""
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("dark_crumbs", TOOL)
    dc = importlib.util.module_from_spec(importlib.util.spec_from_loader("dark_crumbs", loader))
    loader.exec_module(dc)
    crc = lambda name: dc.crc16(name.encode())
    kallsyms = os.path.join(tmp, "kallsyms")
    fns = ["bcm4377_suspend", "bcm4377_recover_power_lost", "hci_dev_close_sync", "dwc3_apple_sleep_prepare_work", "__flush_work",
           "device_suspend", "atcphy_poll"]
    with open(kallsyms, "w") as f:
        f.write("0000000000000000 T _text\n0000000000000000 t __flush_work\n0000000000000000 t device_suspend\n"
                "0000000000000000 t bcm4377_suspend\t[hci_bcm4377]\n0000000000000000 t bcm4377_recover_power_lost\t[hci_bcm4377]\n"
                "0000000000000000 T hci_dev_close_sync\t[bluetooth]\n0000000000000000 t dwc3_apple_sleep_prepare_work\t[dwc3_apple]\n"
                "0000000000000000 t atcphy_poll\t[phy_apple_atc]\n0000000000000000 t bcm4377_suspend\t[other]\n")
    rc, out, err = tool("syms", kallsyms)
    check(rc == 0 and out.split("\n") == sorted(fns + ["_text"]) + [""], "syms: every name of a kallsyms once, without its module, sorted", out + err)
    syms = os.path.join(tmp, "syms.txt")
    with open(syms, "w") as f:
        f.write(out)
    devs = ["0000:01:00.1", "382280000.usb", "soc", "input4"]
    # names that share 0000:01:00.1's low crc byte, so that a restart leaves more than one
    twin = next(n for n in (f"twin{i}" for i in range(100000)) if crc(n) & 0xFF == crc(devs[0]) & 0xFF)
    names = os.path.join(tmp, "stuck-names.txt")
    with open(names, "w") as f:
        f.write("\n".join(devs + [twin]) + "\n")

    def both(seven):
        return (tool("decode", "--names", names, "--syms", syms, *hrow(seven))[1],
                tool("decode", "--syms", syms, "--names", names, *hrow(seven, True))[1])

    sched = ["__switch_to", "sched:__schedule", "sched:schedule", "sched:schedule_timeout", "sched:wait_for_completion"]

    def stuck(dev, frames, running=0, before=("l", "2", "f", "5"), after=("p",)):
        return written(*before, "T", dev, str(running), str(len(frames)), *frames, *after)

    # the hang of 12-04 as s2rdw had it: bcm4377_suspend() in flush_work()
    seven, n = stuck(devs[0], sched + ["__flush_work", "flush_work", "bcm4377_suspend [hci_bcm4377]", "pci_pm_suspend", "dpm_run_callback"])
    now, later = both(seven)
    d, f = crc(devs[0]), crc("bcm4377_suspend")
    check(seven[1:] == [0x39 | 0x80, d & 0xFF, f & 0xFF, f >> 8, d >> 8, dc.check_byte([0x39, d & 0xFF, d >> 8, f & 0xFF, f >> 8])],
          "s2rhd: a callback stuck in flush_work(): 0x39, the device's crc16 with its high byte at 0x600d, the function's "
          "whole in the bytes that last, the panic's bit", [f"{x:02x}" for x in seven])
    check("STUCK for 60 s" in now and f"The device: {devs[0]}\n" in now and "Where its task waits: bcm4377_suspend (crc16" in now
          and "flush of a work item" in now and "PANICKED" in now and "lost in a restart" not in now,
          "s2rhd: the stuck record read in the boot that wrote it names the device and the function", now)
    check("STUCK for 60 s" in later and f"one of {devs[0]}, {twin}\n" in later and "Where its task waits: bcm4377_suspend (crc16" in later
          and "flush of a work item" in later and "lost in a restart" in later,
          "s2rhd: after a restart the stuck record still names the function, and the device to its low byte", later)
    for frames, phase, fn, what in (
            (sched + ["hci_dev_close_sync [bluetooth]", "bcm4377_recover_power_lost [hci_bcm4377]"], 0x38, "hci_dev_close_sync", "itself"),
            (["sched:__schedule", "sched:mutex_lock", "device_suspend"], 0x38, "device_suspend", "itself"),
            (sched + ["__flush_work", "__cancel_work_sync", "cancel_work_sync", "bcm4377_suspend [hci_bcm4377]"], 0x3A, "bcm4377_suspend", "cancel of a work item"),
            (sched + ["__flush_work", "__cancel_work_sync", "disable_delayed_work_sync", "bcm4377_suspend [hci_bcm4377]"], 0x3A, "bcm4377_suspend", "cancel of a work item"),
            (sched + ["cancel_delayed_work_sync", "dwc3_apple_sleep_prepare_work [dwc3_apple]"], 0x3A, "dwc3_apple_sleep_prepare_work", "cancel of a work item"),
            (sched + ["msleep", "atcphy_poll [phy_apple_atc]"], 0x3B, "atcphy_poll", "msleep()"),
            (sched + ["__flush_workqueue", "drain_workqueue", "hci_dev_close_sync [bluetooth]"], 0x3C, "hci_dev_close_sync", "flush or a drain of a workqueue"),
            (sched + ["__flush_work", "msleep", "bcm4377_suspend"], 0x3B, "bcm4377_suspend", "msleep()")):
        seven, n = stuck(devs[1], frames)
        later = both(seven)[1]
        check(seven[1] == phase | 0x80 and seven[3] | seven[4] << 8 == crc(fn) and f"Where its task waits: {fn} (crc16" in later and what in later,
              f"s2rhd: a callback stuck in {frames[-1].split()[0]} below {frames[-2] if len(frames) > 1 else 'nothing'}: {phase:#04x}, {fn}", (seven, later))
    for frames, running, why in ((sched + ["bcm4377_suspend"], 1, "the task runs"), ([], 0, "no stack"),
                                 (["pm_dark_stuck", "dpm_watchdog_handler", "bcm4377_suspend"], 2, "the task the timer interrupted"),
                                 (["sched:__schedule", "sched:schedule"], 0, "only the scheduler's functions"),
                                 (sched + ["__flush_work", "flush_work"], 0, "a flush and nothing above it")):
        seven, n = stuck(devs[2], frames, running)
        now = both(seven)[0]
        check(seven[1] == 0x3D | 0x80 and seven[3] == seven[4] == 0 and "wasn't waiting" in now and "The device: soc\n" in now and "Where its task" not in now,
              f"s2rhd: a stuck callback with {why}: 0x3d and no function", (seven, now))
    seven, n = stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"], after=())
    check(n == 5 * 8 and seven[1] == 0x13, "s2rhd: the watchdog's own call writes nothing to the PMU: the record waits for the panic's notifier", (seven, n))
    seven, n = stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"], before=("l", "0", "q"))
    check(seven[1] == 0x39 | 0x80 and n == 9 and not seven[0] & 0x80,
          "s2rhd: the watchdog's record is written at level 0 and outside a trace too, with the panic's bit at once, and its stamp after it", (seven, n))
    seven, n = stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"], before=("l", "1", "f", "5", "d", "0x22", devs[1]), after=("N", "p"))
    later = both(seven)[1]
    check(seven[1] == 0x22 | 0x80 and n == 6 * 8 + 1 and f"device: {devs[1]}\n" in later and "or the PMU didn't take" in later and "no record of what panicked" in later,
          "s2rhd: a watchdog's record the PMU doesn't take leaves the last crumb with the panic's bit, and the decoder doesn't rule the watchdog out", (seven, n, later))
    seven, n = stuck(devs[0], sched + ["__flush_work", "nobody_knows_me"])
    check("none of the 8 names in the file has that" in both(seven)[1], "s2rhd: a function that isn't in the symbol list is said so", both(seven)[1])
    out = tool("decode", "--names", names, *hrow(stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"])[0], True))[1]
    check("no --syms file" in out and f"crc16 {crc('bcm4377_suspend'):#06x}" in out, "s2rhd: without --syms the function's crc16 is given", out)

    # an oops while a trace runs
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "O", "dwc3_apple_sleep_prepare_work [dwc3_apple]", "device_suspend", "p")
    now, later = both(seven)
    d, f = crc(devs[1]), crc("dwc3_apple_sleep_prepare_work")
    check(seven[1:6] == [0x37 | 0x80, d & 0xFF, f & 0xFF, f >> 8, d >> 8] and "an OOPS while a trace ran" in now
          and "in dwc3_apple_sleep_prepare_work (crc16" in now and f"whose {devs[1]}" in now and "in dwc3_apple_sleep_prepare_work (crc16" in later
          and "PANICKED" in later, "s2rhd: an oops in a trace: 0x37, the last crumb's device, the function it is in", (seven, now, later))
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "O", "first_one", "x", "O", "second_one", "x", "p")
    check(seven[3] | seven[4] << 8 == crc("first_one"), "s2rhd: a second oops doesn't replace the first one's record", seven)
    seven, n = written("l", "1", "q", "O", "first_one", "x", "p")
    check(n == 0, "s2rhd: an oops outside a trace writes nothing", (seven, n))
    seven, n = written("l", "0", "O", "first_one", "x", "p")
    check(n == 0, "s2rhd: an oops at level 0 writes nothing", (seven, n))
    seven, n = stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"], after=("O", "first_one", "x", "p"))
    check(seven[1] == 0x39 | 0x80 and seven[3] | seven[4] << 8 == crc("bcm4377_suspend"), "s2rhd: an oops after the watchdog's record leaves it", seven)
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "O", "bad:0x0", "bcm4377_suspend [hci_bcm4377]", "p")
    check(seven[1] == 0x37 | 0x80 and seven[3] | seven[4] << 8 == crc("bcm4377_suspend") and "in bcm4377_suspend (crc16" in both(seven)[1],
          "s2rhd: an oops at a pc outside the kernel's text records the caller", (seven, both(seven)[1]))
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "O", "0xffff800012345678", "x", "p")
    check(seven[1] == 0x37 | 0x80 and seven[3] == seven[4] == 0 and "no symbol" in both(seven)[1],
          "s2rhd: an oops where kallsyms has no symbol records 0, and the decoder says so", (seven, both(seven)[1]))
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "O", "first_one", "x", "d", "0x22", devs[2], "s", "0x28", "0", "0", "p")
    check(seven[1] == 0x37 | 0x80 and seven[2] == crc(devs[1]) & 0xFF and seven[3] | seven[4] << 8 == crc("first_one") and n == 8 * 8 + 8 + 1 and seven[0] == 0,
          "s2rhd: the panic's notifier writes the oops's record over the crumbs other CPUs wrote after the oops", (seven, n))
    seven, n = stuck(devs[0], sched + ["__flush_work", "bcm4377_suspend"], after=("d", "0x22", devs[2], "T", devs[1], "0", "2", "msleep", "atcphy_poll", "p"))
    check(seven[1] == 0x39 | 0x80 and seven[2] == crc(devs[0]) & 0xFF and seven[3] | seven[4] << 8 == crc("bcm4377_suspend"),
          "s2rhd: of two watchdogs the first one's record is written, over a crumb that came between", seven)
    seven, n = written("l", "1", "O", "first_one", "x", "f", "5", "d", "0x22", devs[1], "p")
    check(seven[1] == 0x22 | 0x80 and n == 6 * 8 + 1,
          "s2rhd: an oops before the trace's first crumb (not a panic yet) leaves no record for a later panic to write", (seven, n))
    # any other panic in a trace: where it came from, off the panic's own stack
    top = ["dark_panic", "notifier_call_chain", "atomic_notifier_call_chain", "vpanic", "panic"]
    serr = top + ["nmi_panic", "arm64_serror_panic", "do_serror", "el1h_64_error_handler", "el1h_64_error"]
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[0], "W", str(len(serr) + 2), *serr, "brcmf_pcie_read_reg32 [brcmfmac]", "brcmf_pcie_pm_enter_D3 [brcmfmac]", "p")
    now, later = both(seven)
    d, f = crc(devs[0]), crc("brcmf_pcie_read_reg32")
    check(seven[1:6] == [0x35 | 0x80, d & 0xFF, f & 0xFF, f >> 8, d >> 8] and n == 6 * 8 + 8 + 1 and seven[0] == 0,
          "s2rhd: a panic out of an SError in a trace: 0x35 with the function it interrupted, in the panic's own write", ([f"{x:02x}" for x in seven], n))
    check("out of an SError" in later and "crc16 " + f"{f:#06x}" in later and f"one of {devs[0]}, {twin}" in later and "PANICKED" in later,
          "s2rhd: the SError's record after a restart: the function's crc16 (not in this list), the device to its low byte", later)
    # the run of 12-04, 14:12: the SError arrived inside the handling of a synchronous abort
    inabort = serr + ["el1_abort", "el1h_64_sync_handler", "el1h_64_sync", "brcmf_pcie_read_tcm32 [brcmfmac]", "brcmf_pcie_send_mb_data [brcmfmac]"]
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[0], "W", str(len(inabort)), *inabort, "p")
    later = both(seven)[1]
    f = crc("brcmf_pcie_read_tcm32")
    check(seven[1] == 0x34 | 0x80 and seven[3] | seven[4] << 8 == f and "inside the handling of a synchronous abort" in later and f"crc16 {f:#06x}" in later,
          "s2rhd: an SError inside a synchronous abort's handling: 0x34 with the function whose access faulted", (seven, later))
    other = serr + ["el1_abort", "some_driver_function", "el1h_64_sync", "an_older_fault"]
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[0], "W", str(len(other)), *other, "p")
    check(seven[1] == 0x35 | 0x80 and seven[3] | seven[4] << 8 == crc("el1_abort"),
          "s2rhd: with anything but the abort's own handlers between the two entries it stays 0x35 and what the SError interrupted", seven)
    cut = inabort[:-2]
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[0], "W", str(len(cut)), *cut, "p")
    check(seven[1] == 0x35 | 0x80 and seven[3] | seven[4] << 8 == crc("el1_abort"),
          "s2rhd: a stack that ends at the abort's entry has nothing past it: 0x35 and what the SError interrupted", seven)
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[1], "W", str(len(top) + 2), *top, "hci_dev_close_sync [bluetooth]", "bcm4377_recover_power_lost", "p")
    later = both(seven)[1]
    check(seven[1] == 0x36 | 0x80 and seven[3] | seven[4] << 8 == crc("hci_dev_close_sync") and "panic() called from hci_dev_close_sync (crc16" in later
          and f"whose {devs[1]}" not in later and "name has" in later,
          "s2rhd: any other panic in a trace: 0x36 with the function that called panic(), looked up one byte before its return address", (seven, later))
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[1], "W", str(len(top)), *top, "p")
    check(seven[1] == 0x22 | 0x80 and n == 6 * 8 + 1, "s2rhd: a panic whose stack ends at panic() leaves the last crumb with its bit", (seven, n))
    seven, n = written("l", "2", "f", "5", "d", "0x22", devs[1], "W", str(len(top) + 1), *top, "hci_dev_close_sync", "N", "p")
    check(seven[1] == 0x22 | 0x80 and n == 6 * 8 + 1, "s2rhd: a panic's record the PMU doesn't take leaves the last crumb with its bit", (seven, n))
    seven, n = written("l", "2", "b", "d", "0x13", devs[1], "u", "W", str(len(top) + 1), *top, "hci_dev_close_sync", "p")
    later = both(seven)[1]
    check(seven[1] == 0x36 | 0x80 and seven[2] == 0 and seven[5] == 0 and seven[3] | seven[4] << 8 == crc("hci_dev_close_sync") and n == 8 + 1 and seven[0] == 0
          and "no crumb of that trace had been written" in later and "panic() called from hci_dev_close_sync" in later,
          "s2rhd: a panic in a trace whose first crumb the PMU's bus refused still leaves its record, with no device", (seven, n, later))
    zname = next(x for x in (f"zero{i}" for i in range(1000000)) if crc(x) == 0)
    znames = os.path.join(tmp, "zero-names.txt")
    with open(znames, "w") as f:
        f.write("\n".join(devs + [zname]) + "\n")
    out = tool("decode", "--names", znames, "--syms", syms, *hrow(seven, True))[1]
    check(f"ends in 0x00 (its high byte was lost in the restart): {zname} in the names file" in out and "no crumb of that trace had been written" in out
          and "of which the names file has none" in later,
          "s2rhd: zero device bytes are left open, and a name whose crc16 fits them is shown", out)
    seven, n = written("l", "2", "q", "S", "W", str(len(top) + 1), *top, "hci_dev_close_sync", "P", "some message")
    check(seven[1] == 0x3E | 0x80, "s2rhd: outside a trace a panic in a sleep is still the 0x3e record of its message", seven)
    seven, n = stuck(devs[0], ["__switch_to", "sched:__schedule", "sched:schedule", "the_caller_of_a_noreturn"], after=("p",))
    check(seven[3] | seven[4] << 8 == crc("the_caller_of_a_noreturn"), "s2rhd: the stuck task's frames are looked up one byte before their return addresses", seven)
    seven, n = written("l", "1", "f", "5", "d", "0x22", devs[1], "p")
    later = both(seven)[1]
    check(seven[1] == 0x22 | 0x80 and "no record of what panicked" in later and "or the PMU didn't take" in later
          and f"device: {devs[1]}\n" in later,
          "s2rhd: any other panic in a trace leaves the last crumb with its bit, and the decoder says what that does and doesn't rule out", later)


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
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(rc == 0 and "phase 0x22: the suspend, suspend phase, of the sleep after the dark wake" in out
              and "device: 290400000.smc\n" in out and "crumb 1 of that boot" in out and "STARTED" in out and "dry run" not in out,
              "a device's crumb from the kernel's writer names the device and the phase, and says what \"last\" means", out)
        check(n == 7, "a crumb is seven PMU writes: the check byte zeroed, then the record's six bytes", n)

        six, n = written("d", "0x22", "290400000.smc", "d", "0x22", "0-0f")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("device: 0-0f\n" in out and "crumb 2 of" in out, "the second crumb replaces the first", out)
        check(n == 14, "every crumb is the whole record again", n)

        six, _ = written("f", "300", "d", "0x11", "macsmc-power")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("crumb 301 of" in out and "device: macsmc-power" in out and "resume, noirq phase" in out,
              "a count over 255 is read from both of its bytes", out)
        check("asynchronously" in out, "a noirq resume crumb of a dark wake carries the caveat about callbacks already running", out)

        for phase, words in ((0x11, "a resume, noirq phase"), (0x12, "a resume, early phase"), (0x13, "a resume, resume phase"),
                             (0x14, "a resume, complete phase"), (0x21, "the suspend, prepare phase, of the sleep after"),
                             (0x22, "the suspend, suspend phase, of the sleep after"), (0x23, "the suspend, late phase, of the sleep after"),
                             (0x24, "the suspend, noirq phase, of the sleep after")):
            six, _ = written("d", hex(phase), "rfkill")
            rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
            check(rc == 0 and words in out and "device: rfkill" in out, f"phase {phase:#04x} reads as \"{words}\"", out)

        six, _ = written("d", "0x13", "soc", "s", "0x20", "1", "0")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("suspending again" in out and "re-entry 1" in out and "device:" not in out, "the step 0x20 with its re-entry number", out)
        six, _ = written("s", "0x28", "0", "0")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("prepare and suspend callbacks were done" in out and "no late or noirq callback had started" in out and "0x8308" in out,
              "the step 0x28: prepare and suspend done, late and noirq still to come, the driver's notes next", out)
        six, _ = written("s", "0x2e", "16", "0")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("the devices' suspend failed with error -16" in out, "the step 0x2e with its error", out)
        six, _ = written("s", "0x2f", "0", "1")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("result 0;" in out and "its wake was dark" in out and "saved before the run" in out, "the step 0x2f: result 0, a dark wake, and the stale-record caveat", out)
        six, _ = written("s", "0x2f", "16", "0")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("result -16;" in out and "a full one" in out, "the step 0x2f: an error, a full wake", out)

        six, n = written("q", "d", "0x22", "soc", "s", "0x20", "1", "0")
        check(six == [0] * 6 and n == 0, "the kernel's writer writes nothing while no dark wake is traced", (six, n))

        # --- a busy SPMI controller, a reset inside a record, a panic --------------------------------
        six, n = written("d", "0x13", "soc", "b", "s", "0x20", "1", "0", "d", "0x21", "rfkill", "u", "d", "0x21", "0-0f")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(n == 14 and "prepare phase" in out and "device: 0-0f\n" in out and "crumb 4 of" in out,
              "records the busy controller refused leave nothing, and the next one has its own phase and a count that skipped them", out)
        six, n = written("d", "0x13", "soc", "b", "d", "0x22", "rfkill")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(n == 7 and "resume phase" in out and "device: soc\n" in out and "crumb 1 of" in out,
              "with the controller busy to the end, the last whole record stands", out)
        for cut in range(1, 7):
            six, _ = written("d", "0x13", "soc", "c", str(cut), "d", "0x22", "290400000.smc")
            rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
            check(rc == 0 and out.startswith("not a whole record") and "cut a record short" in out and "device:" not in out,
                  f"a reset after {cut} of a record's seven writes: said to be cut short, no device named", out)
        # Pullfrog on #159: phase 0x22 at count 2, then 0x23 at count 3: both changed bytes flip bit 0, which an XOR
        # over the bytes alone doesn't see. The zeroed check byte does.
        for cut in range(1, 7):
            six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "c", str(cut), "d", "0x23", "rfkill")
            rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
            check(rc == 0 and out.startswith("not a whole record") and "device:" not in out,
                  f"0x22 at count 2 to 0x23 at count 3, a reset after {cut} writes: not read as the old device in the new phase", out)
        six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "c", "0", "d", "0x23", "rfkill")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("suspend phase" in out and "device: 290400000.smc" in out and "crumb 2 of" in out,
              "a reset before a record's first write leaves the one before it whole", out)
        # Pullfrog on #159: a byte the PMU didn't take mustn't be followed by the rest and a check byte that passes.
        six, _ = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "n", "0", "d", "0x23", "rfkill")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("suspend phase" in out and "device: 290400000.smc" in out and "crumb 2 of" in out,
              "the zeroing not taken by the PMU: nothing more is sent, the record before stands", out)
        for deaf in range(1, 7):
            six, n = written("d", "0x22", "soc", "d", "0x22", "290400000.smc", "n", str(deaf), "d", "0x23", "rfkill")
            rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
            check(n == 14 + deaf and out.startswith("not a whole record") and "device:" not in out,
                  f"write {deaf} of a record not taken by the PMU: nothing is sent after it, and no device is named", (n, out))
        six, _ = written("d", "0x22", "soc", "n", "3", "d", "0x23", "rfkill", "n", "-1", "d", "0x23", "0-0f")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("late phase" in out and "device: 0-0f" in out and "crumb 3 of" in out, "the record after one the PMU dropped is whole again", out)
        six, _ = written("d", "0x22", "290400000.smc", "p")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(six[0] == 0xA2 and "PANICKED" in out and "suspend phase" in out and "device: 290400000.smc" in out,
              "a panic sets bit 7 of the phase, and the record still reads", (six, out))
        six, _ = written("d", "0x22", "290400000.smc", "p", "d", "0x11", "soc")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("PANICKED" not in out and "device: soc" in out, "the next record carries no panic mark of an earlier one", out)
        six, n = written("p")
        check(six == [0] * 6 and n == 0, "a panic before any record writes nothing", (six, n))
        six, n = written("d", "0x22", "soc", "q", "p")
        check(six[0] == 0x22, "a panic outside a traced dark wake leaves the record as it is", six)
        six, n = written("b", "d", "0x22", "soc", "p")
        check(six == [0] * 6, "a panic with no record written (the controller was busy) writes nothing", six)

        # --- the dry run, and an oops made a panic while a trace runs ---------------------------------
        six, n = written("q", "y")
        rc, out, _ = tool("decode", "--old", *row(six))
        check(six[0] == 0x6A and n == 7 and "dry run had started" in out and "bit 6" in out, "the dry run's first record is 0x2a with bit 6", (six, out))
        six, _ = written("q", "y", "d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(six[0] == 0x62 and "in a dry run" in out and "phase 0x22: the suspend, suspend phase\n" in out and "device: 290400000.smc" in out,
              "a device's crumb in the dry run has bit 6 and reads as the dry run's", (six, out))
        six, _ = written("q", "y", "d", "0x11", "soc")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("phase 0x11: the resume, noirq phase\n" in out and "asynchronously" not in out,
              "a noirq resume crumb of the dry run has no async caveat (it was one at a time from the start)", out)
        six, _ = written("q", "y", "d", "0x22", "soc", "p")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(six[0] == 0xE2 and "PANICKED" in out and "in a dry run" in out and "device: soc" in out, "a panic in the dry run keeps both bits", (six, out))
        six, _ = written("q", "y", "d", "0x13", "soc", "s", "0x2f", "0", "0", "e", "d", "0x11", "rfkill")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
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
            rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
            check(n == 7 and "suspend phase" in out and "device: 290400000.smc" in out and "crumb 1 of" in out,
                  f"level {level}: no crumb in the late, noirq and early phases, and none counted", (n, out))
            six, n = written("l", str(level), "d", "0x21", "soc", "d", "0x22", "soc", "d", "0x13", "soc", "d", "0x14", "rfkill", "s", "0x28", "0", "0")
            check(n == 35, f"level {level}: prepare, suspend, resume, complete and the steps are written", n)
            check(oops("l", str(level), "a", "q", "a") == [f"oops=one{one}", "oops=one0"],
                  f"level {level}: the devices are {'handled one at a time while a trace runs' if one else 'in their usual order'}", oops("l", str(level), "a", "q", "a"))
        check(oops("a", "q", "a") == ["oops=one1", "oops=one0"], "level 3: one at a time while a trace runs, not after it", oops("a", "q", "a"))
        check("Below level 3" in tool("decode", "--old", "--names", names, *row(written("d", "0x22", "soc")[0]))[1],
              "a device's crumb says what the lower levels leave out")

        # --- the detail records: at any level, without the lock, and the panic's bit after them ------
        six, n = written("l", "0", "q", "b", "D", "0x31", "110", "0xff", "4", "0xff", "P", "SEP SLEEP failed after send: ret -110 reply_valid 0 result 0xff state 0xff")
        rc, out, _ = tool("decode", "--old", *row(six))
        check(six[0] == 0xB1 and n == 8 and "PANICKED" in out and "sleep request FAILED" in out and "-110 (ETIMEDOUT)" in out
              and "no answer was read" in out and "the wait for the answer ran out" in out and "actual 0xf, target 0xf" in out,
              "0x31 at level 0 with the controller's lock busy: written, the panic adds its bit, and it reads as the enclave's failure", (six, n, out))
        six, _ = written("D", "0x31", "121", "3", "1", "0x0f")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("-121 (EREMOTEIO)" in out and "result reads 0x03" in out and "the enclave answered" in out and "no answer" not in out
              and "no panic mark" in out, "0x31 with an answer that reports an error, and no panic bit said as such", out)
        six, _ = written("D", "0x32", "110", "0", "2", "0xf4", "P", "x")
        rc, out, _ = tool("decode", "--old", *row(six))
        check(six[0] == 0xB2 and "did NOT power-gate" in out and "DEV_DISABLE" in out and "actual 0xf, target 0x4" in out, "0x32 reads as the gate that didn't close", out)
        msg = "Apple committed sleep returned without physical wake: -16"
        six, n = written("l", "0", "q", "S", "P", msg)
        rc, out, _ = tool("decode", "--old", *row(six))
        check(six[0] == 0xBE and n == 7 and repr(msg) in out and "57 characters" in out,
              "a panic in a sleep with nothing traced leaves its message's crc, length and first character, and the reader finds the message", (six, out))
        again, _ = written("l", "0", "q", "S", "P", msg, "S", "P", msg)
        check(again == six and "has no count" in out and "0x8308" in out,
              "the same panic twice leaves the same bytes, and the reader says a detail record can't tell a kept one from a repeat", (again, out))
        six, n = written("l", "0", "q", "P", msg)
        check(six == [0] * 6 and n == 0, "a panic outside a sleep, nothing traced, writes nothing", (six, n))
        six, _ = written("l", "0", "q", "S", "P", "something nobody listed")
        rc, out, _ = tool("decode", "--old", *row(six))
        check("none of the messages known here fits" in out and "23 characters" in out, "a message that isn't in the reader's list is said, not guessed", out)
        six, _ = written("l", "0", "q", "S", "P", "x" * 300)
        rc, out, _ = tool("decode", "--old", *row(six))
        check("255 characters or more" in out, "a long message's length is capped", out)
        six, _ = written("d", "0x22", "290400000.smc", "S", "P", msg)
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check(six[0] == 0xA2 and "device: 290400000.smc" in out, "a panic while a trace runs keeps the crumb, and only adds its bit", (six, out))
        rc, out, _ = tool("decode", "--old", *row([0x35, 1, 2, 3, 4, 0x80 | (0x5A ^ 0x35 ^ 1 ^ 2 ^ 3 ^ 4)]))
        check("detail 0x35: not one the kernel writes" in out and "01 02 03 04" in out, "a detail phase the kernel doesn't write shows its four values", out)
        text = open(PATCH).read()
        check(text.count("pm_dark_detail(0x31, -ret, c->reply_result,") == 1 and text.count("pm_dark_detail(0x32, -c->gate_ret, 0,") == 1
              and text.index("pm_dark_detail(0x31,") < text.index('panic("SEP SLEEP failed after send') and
              text.index("pm_dark_detail(0x32,") < text.index('panic("SEP SLEEP did not gate after send'),
              "the patch writes 0x31 and 0x32 before the enclave's two panics, with the values the reader takes them for")
        check("+int pm_dark_level;\n" in text and "+static bool pm_dark_dry_run;\n" in text,
              "the patch leaves the level at 0 and the dry run off until they are asked for")

        # --- the decoder alone ---------------------------------------------------------------------
        rc, out, _ = tool("decode", "--old", *row([0] * 6))
        check(rc == 0 and out.startswith("no crumbs"), "six zero bytes: no crumbs", out)
        six, _ = written("d", "0x22", "290400000.smc")
        rc, out, _ = tool("decode", "--old", *row(six))
        check(rc == 0 and "no --names file" in out and "crc16 0x" in out, "without --names the crc is shown, no device", out)
        six, _ = written("d", "0x22", "not-in-the-list")
        rc, out, _ = tool("decode", "--old", "--names", names, *row(six))
        check("none of the 5 names" in out, "a crc no listed name has is said, not guessed", out)
        rc, out, _ = tool("decode", "--old", *row([0xB1, 0xC1, 0xDF, 0xE1, 0, 0]))
        check(rc == 0 and "lost in a restart" in out and "nor from another writer's bytes (the loader's own crumbs" in out,
              "the first layout: with 0 at 0x600d and 0x600e the bytes are read as a record after a restart, and the loader's own crumbs are named as another reading", out)
        rc, out, _ = tool("decode", "--old", *row([0xB1, 0xC1, 0xDF, 0xE1, 0x55, 0]))
        check(rc == 0 and out.startswith("not a whole record") and "Incomplete or not the kernel's" in out and "something else wrote here" in out,
              "the first layout: 0 at 0x600e alone is a record cut short or another writer's", out)
        # The rows of 2026-12-04 after the two lid runs' restarts (results/dw-20261203/lid-20261204/).
        with open(os.path.join(tmp, "n4"), "w") as f:
            f.write("0000:01:00.1\ndma1chan14\ninput2\n")
        rc, out, _ = tool("decode", "--old", "--names", os.path.join(tmp, "n4"), "0x6000: 00 30 00 30 00 00 00 00 a0 22 0d 07 57 00 00 00")
        check(rc == 0 and "crumb 1805 of that boot" in out and "crc16 ends in 0x57" in out and "device: one of 0000:01:00.1, dma1chan14 " in out
              and "phase 0x22: the suspend, suspend phase, of the sleep after the dark wake" in out and "can't tell that from a record cut short" in out,
              "the first layout after a restart: the phase, the count, and the names whose crc16 ends in the byte that is left", out)
        rc, out, _ = tool("decode", "--old", *row([0x22, 0x01, 0x00, 0x34, 0x12, 0xEE]))
        check(rc == 0 and out.startswith("not a whole record") and "aren't a record of the kernel's" in out,
              "a record of the first layout (ee at 0x600e) isn't read as this one's", out)
        junk = [0x15, 1, 0, 2, 3]
        rc, out, _ = tool("decode", "--old", *row(junk + [0x80 | (0x5A ^ 0x15 ^ 1 ^ 0 ^ 2 ^ 3)]))
        check(rc == 0 and "not one the kernel writes" in out, "a phase the kernel doesn't write, with a passing check byte, is said", out)
        six, _ = written("d", "0x22", "290400000.smc")

        line = "0x6000: " + " ".join(row(six)) + " "
        rc, out, _ = tool("decode", "--old", "--names", names, line)
        rc2, out2, _ = tool("decode", "--old", "--names", names, *line.split())
        check(rc == 0 and rc2 == 0 and out == out2 and "phase 0x22" in out, "the whole line of `sleep-test notes`, as one argument or many", out + out2)
        rc, out, err = tool("decode", "--old", *row(six)[:15])
        check(rc == 2 and "16 bytes" in err and not out, "fifteen bytes are refused", err)
        rc, out, err = tool("decode", "--old", *(row(six)[:15] + ["zz"]))
        check(rc == 2 and not out, "a word that isn't hex is refused", err)
        rc, out, err = tool("decode", "--old", *(row(six)[:15] + ["123"]))
        check(rc == 2 and "not a byte" in err, "a word that isn't two digits is refused", err)
        rc, out, err = tool()
        check(rc == 2 and "dark-crumbs decode" in err, "no arguments: the usage, exit 2", err)

        # --- the patch and the reader agree on where the bytes are -----------------------------------
        text = open(PATCH).read()
        check("#define PMU_DARK_BASE\t\t0x6009" in text and "#define PMU_DARK_BYTES\t\t6" in text
              and "ok = apple_sleep_dark_put(s, PMU_DARK_BYTES - 1, 0);" in text and "for (i = 0; ok && i < n; i++)\n+\t\tok = apple_sleep_dark_put(s, i, rec[i]);" in text
              and text.index("ok = apple_sleep_dark_put(s, PMU_DARK_BYTES - 1, 0);") < text.index("ok = apple_sleep_dark_put(s, i, rec[i]);"),
              "the patch zeroes the check byte, then writes a record's bytes in order from 0x6009 and stops at the first that fails, the row's bytes 9..14 as the reader takes them")
        head_checks(tmp, cc, names)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


main()
print("FAILED: %d" % failed if failed else "all passed")
sys.exit(1 if failed else 0)
