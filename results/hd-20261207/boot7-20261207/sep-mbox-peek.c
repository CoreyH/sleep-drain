// Read-only: the two control words of the Secure Enclave's mailbox on T6000 (apple,asc-mailbox-v4 at
// 0x396408000): A2I_CONTROL (+0x110, host to enclave) and I2A_CONTROL (+0x114, enclave to host). Bit 16 is
// "full", bit 17 "empty". Neither read takes a message out (that is I2A_RECV, which this never touches).
// Refuses unless the live device tree has that mailbox with that compatible. N samples, one every 200 ms.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#define BASE 0x396408000UL
int main(int argc, char **argv)
{
	int n = argc > 1 ? atoi(argv[1]) : 3;
	char buf[128] = {0};
	FILE *f = fopen("/proc/device-tree/soc/mbox@396408000/compatible", "r");
	if (!f || fread(buf, 1, sizeof(buf) - 1, f) < 1 || !memmem(buf, sizeof(buf), "apple,asc-mailbox-v4", 20) ||
	    strcmp(buf, "apple,t6000-asc-mailbox")) {
		fprintf(stderr, "not a T6000 with the enclave's mailbox at %#lx\n", BASE);
		return 2;
	}
	int fd = open("/dev/mem", O_RDONLY | O_SYNC);
	if (fd < 0) { perror("/dev/mem"); return 1; }
	volatile uint32_t *p = mmap(NULL, 0x4000, PROT_READ, MAP_SHARED, fd, BASE);
	if (p == MAP_FAILED) { perror("mmap"); return 1; }
	for (int i = 0; i < n; i++) {
		uint32_t a2i = p[0x110 / 4], i2a = p[0x114 / 4];
		struct timespec ts; clock_gettime(CLOCK_REALTIME, &ts);
		struct tm tm; localtime_r(&ts.tv_sec, &tm);
		printf("%02d:%02d:%02d.%03ld A2I_CONTROL %#010x (host to enclave: %s%s) I2A_CONTROL %#010x (enclave to host: %s%s)\n",
		       tm.tm_hour, tm.tm_min, tm.tm_sec, ts.tv_nsec / 1000000, a2i,
		       a2i & (1u << 17) ? "empty" : "NOT empty", a2i & (1u << 16) ? ", full" : "", i2a,
		       i2a & (1u << 17) ? "empty" : "NOT empty", i2a & (1u << 16) ? ", full" : "");
		fflush(stdout);
		usleep(200000);
	}
	return 0;
}
