// sep-words (T6000, as root): two read-only 32-bit loads through /dev/mem.
//
//   sep-words
//
// The Secure Enclave's power word (PMGR, 0x28e580c00: target in bits 0-3,
// actual in bits 4-7, the auto level in bits 24-27) and the PMGR control word
// whose bit 2 makes the sleep sequencer wait for the enclave's power gate
// (0x28e0cc200; upstream's sleep-t6000.h calls it sep-pg and the bit
// T6000_SEP_PG_WAIT). The second one is outside the windows the device tree
// gives the PMGR, which is why pmgr-peek doesn't read it. As
// results/sep-pg-peek-20261123/peek4.c read them on 2026-11-23, without the
// engine's two words.
//
// Each read is announced and flushed before it is made, so a read that faults
// shows which it was. Nothing is ever written. The mapping is one 16 KiB page.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <unistd.h>

#define PG 0x4000UL
#define SEP_PS 0x28e580c00ULL
#define SEP_PG 0x28e0cc200ULL

static uint32_t rd(int fd, uint64_t pa)
{
	void *p = mmap(NULL, PG, PROT_READ, MAP_SHARED, fd, (off_t)(pa & ~(PG - 1)));
	uint32_t v;

	if (p == MAP_FAILED) {
		perror("sep-words: mmap");
		exit(1);
	}
	__asm__ volatile("ldr %w0, [%1]" : "=r"(v) : "r"((const char *)p + (pa & (PG - 1))));
	munmap(p, PG);
	return v;
}

static void say(const char *s)
{
	fputs(s, stdout);
	fflush(stdout);
	fsync(1);
}

int main(void)
{
	char line[160];
	uint32_t v;
	int fd = open("/dev/mem", O_RDONLY | O_SYNC);

	if (fd < 0) {
		perror("sep-words: /dev/mem");
		return 1;
	}
	say("0x28e580c00 reading...\n");
	v = rd(fd, SEP_PS);
	snprintf(line, sizeof(line), "0x28e580c00 = 0x%08x  SEP power word: target %x, actual %x, auto %x\n",
		 v, v & 0xf, (v >> 4) & 0xf, (v >> 24) & 0xf);
	say(line);
	say("0x28e0cc200 reading...\n");
	v = rd(fd, SEP_PG);
	snprintf(line, sizeof(line), "0x28e0cc200 = 0x%08x  sep-pg: wait bit (2) %s\n", v, v & 4 ? "set" : "clear");
	say(line);
	close(fd);
	return 0;
}
