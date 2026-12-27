/* keep SECONDS CPU...: keeps the named CPUs from resting, at the lowest priority there is (SCHED_IDLE) and asking for no clock speed (uclamp max 0).
 * KEEP=fast leaves the clock request alone. Exits by itself. Run it in background.slice, otherwise the desktop's clock hint applies to it. */
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#include <signal.h>
struct attr { uint32_t size, policy; uint64_t flags; int32_t nice; uint32_t prio; uint64_t rt, dl, per; uint32_t umin, umax; };
int main(int c, char **v)
{
	double secs = atof(v[1]); const char *m = getenv("KEEP"); int slow = !m || strcmp(m, "fast");
	for (int i = 2; i < c; i++) if (!fork()) {
		prctl(PR_SET_PDEATHSIG, SIGKILL); cpu_set_t s; CPU_ZERO(&s); CPU_SET(atoi(v[i]), &s); if (sched_setaffinity(0, sizeof s, &s)) return 1;
		struct attr a = { .size = sizeof a, .policy = 5 /* SCHED_IDLE */ }; if (slow) { a.flags = 0x20 | 0x40; a.umin = 0; a.umax = 0; }
		if (syscall(SYS_sched_setattr, 0, &a, 0)) { perror("sched_setattr"); return 1; }
		struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); double end = t.tv_sec + t.tv_nsec / 1e9 + secs;
		do { for (int k = 0; k < 2000; k++) asm volatile("isb"); clock_gettime(CLOCK_MONOTONIC, &t); } while (t.tv_sec + t.tv_nsec / 1e9 < end);
		return 0;
	}
	int r = 0, st; while (wait(&st) > 0) r |= st; return !!r;
}
