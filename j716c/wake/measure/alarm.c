/* alarm CPU GAP_US N: sleeps on CPU for GAP_US with a precise timer and prints how late it wakes and at what clock. Nothing else is awake unless the caller arranges it. */
#define _GNU_SOURCE
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/prctl.h>
#include <time.h>
static inline uint64_t cyc(void) { uint64_t v; asm volatile("isb; mrs %0, cntvct_el0" : "=r"(v)); return v; }
static int cmp(const void *a, const void *b) { double x = *(double *)a - *(double *)b; return (x > 0) - (x < 0); }
int main(int c, char **v)
{
	if (c < 4) return 2;
	int n = atoi(v[3]); long gap = atof(v[2]) * 1e3; double *l = calloc(n, 8), *g = calloc(n, 8); cpu_set_t s; CPU_ZERO(&s); CPU_SET(atoi(v[1]), &s);
	if (sched_setaffinity(0, sizeof s, &s) || prctl(PR_SET_TIMERSLACK, 1)) return 1;
	for (int i = 0; i < n; i++) {
		struct timespec t, e; clock_gettime(CLOCK_MONOTONIC, &t); t.tv_nsec += gap; while (t.tv_nsec >= 1000000000) t.tv_nsec -= 1000000000, t.tv_sec++;
		clock_nanosleep(CLOCK_MONOTONIC, TIMER_ABSTIME, &t, 0); clock_gettime(CLOCK_MONOTONIC, &e); l[i] = (e.tv_sec - t.tv_sec) * 1e6 + (e.tv_nsec - t.tv_nsec) / 1e3;
		uint64_t a = cyc(), k = 100, x = 1; asm volatile("1: add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; subs %0,%0,#1; b.ne 1b" : "+r"(k), "+r"(x) :: "cc"); g[i] = 1000.0 / (cyc() - a);
	}
	qsort(l, n, 8, cmp); qsort(g, n, 8, cmp); printf("late %6.2f us (middle) %6.2f (slowest tenth)  clock on waking %.2f GHz\n", l[n / 2], l[n * 9 / 10], g[n / 2]); return 0;
}
