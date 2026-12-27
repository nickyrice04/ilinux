/* spin SECONDS CPU MODE: one busy core of a given kind, lowest priority. MODE: plain, yield, isb. For pricing a waiting core. */
#define _GNU_SOURCE
#include <sched.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
int main(int c, char **v)
{
	if (c < 4) return 2;
	cpu_set_t s; CPU_ZERO(&s); CPU_SET(atoi(v[2]), &s); struct sched_param p = { 0 }; if (sched_setaffinity(0, sizeof s, &s) || sched_setscheduler(0, SCHED_IDLE, &p)) return 1;
	double end = now() + atof(v[1]);
	while (now() < end) for (int k = 0; k < 4000; k++) { if (*v[3] == 'y') asm volatile("yield"); else if (*v[3] == 'i') asm volatile("isb"); else asm volatile("nop"); }
	return 0;
}
