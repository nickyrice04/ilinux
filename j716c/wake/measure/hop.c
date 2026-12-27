/* hop A B GAP_US N [NEIGHBOUR MODE]: how long does CPU B take to answer a wake-up from CPU A after GAP_US of rest?
 * A never sleeps (it spins between rounds), so only B's group can power down. B blocks in read(), like any waiting program.
 * After waking, B runs 64 short fixed pieces of work and times each one, which gives its real clock speed from the first microsecond on.
 * NEIGHBOUR runs beside B for the whole test. MODE: spin, isb, yield, wfe (no wait instruction that needs an interrupt).
 * Changes nothing. Prints one JSON line. */
#define _GNU_SOURCE
#include <pthread.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/eventfd.h>
#include <unistd.h>
static inline uint64_t now(void) { uint64_t v; asm volatile("isb; mrs %0, cntvct_el0" : "=r"(v)); return v; } /* 1 GHz here */
static void pin(int c) { cpu_set_t s; CPU_ZERO(&s); CPU_SET(c, &s); if (sched_setaffinity(0, sizeof s, &s)) { perror("pin"); exit(1); } }
#define SEG 64
#define ADDS 3000
static inline void piece(void) { uint64_t n = ADDS / 10, x = 1; asm volatile("1: add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; add %1,%1,#1; subs %0,%0,#1; b.ne 1b" : "+r"(n), "+r"(x) :: "cc"); }
static int fa, fb, B, NB, N; static const char *mode; static _Atomic uint64_t sent; static _Atomic int quit;
static uint32_t *lat, *back; static uint32_t (*seg)[SEG], (*at)[SEG];
static void *wakee(void *z) { (void)z; pin(B); uint64_t v; for (int i = 0; i < N; i++) { if (read(fb, &v, 8) != 8) break; uint64_t t = now(); lat[i] = t - sent; uint64_t p = t; for (int k = 0; k < SEG; k++) { piece(); uint64_t q = now(); at[i][k] = p - t; seg[i][k] = q - p; p = q; } v = 1; if (write(fa, &v, 8) != 8) break; } return 0; }
static void *neigh(void *z) { (void)z; pin(NB); if (!strcmp(mode, "spin")) while (!quit) ; else if (!strcmp(mode, "isb")) while (!quit) asm volatile("isb"); else if (!strcmp(mode, "yield")) while (!quit) asm volatile("yield"); else while (!quit) asm volatile("wfe"); return 0; }
static int cmp(const void *a, const void *b) { uint32_t x = *(uint32_t *)a, y = *(uint32_t *)b; return (x > y) - (x < y); }
static double q(uint32_t *v, double f) { qsort(v, N, 4, cmp); return v[(int)((N - 1) * f)] / 1e3; }
int main(int c, char **v)
{
	if (c < 5) return 2;
	int A = atoi(v[1]); B = atoi(v[2]); double gap = atof(v[3]) * 1e3; N = atoi(v[4]); pthread_t w, nb; if (c > 6) { NB = atoi(v[5]); mode = v[6]; }
	lat = calloc(N, 4); back = calloc(N, 4); seg = calloc(N, sizeof *seg); at = calloc(N, sizeof *at); fa = eventfd(0, EFD_NONBLOCK); fb = eventfd(0, 0); pin(A);
	pthread_create(&w, 0, wakee, 0); if (mode) pthread_create(&nb, 0, neigh, 0); uint64_t t = now(); while (now() - t < 20000000) ;
	for (int i = 0; i < N; i++) { uint64_t x = 1; sent = now(); if (write(fb, &x, 8) != 8) return 1; while (read(fa, &x, 8) != 8) ; t = now(); while (now() - t < gap) ; }
	quit = 1; pthread_join(w, 0); if (mode) pthread_join(nb, 0);
	uint32_t *s = malloc(N * 4); printf("{\"a\":%d,\"b\":%d,\"gap_us\":%g,\"n\":%d,\"neighbour\":\"%s\",\"us\":[%.2f,%.2f,%.2f],\"ghz\":[", A, B, gap / 1e3, N, mode ? mode : "none", q(lat, .5), q(lat, .9), q(lat, .99));
	int first = 1; for (int k = 0; k < SEG; k = k < 4 ? k + 1 : k * 2) { for (int i = 0; i < N; i++) s[i] = at[i][k]; double when = q(s, .5); for (int i = 0; i < N; i++) s[i] = seg[i][k]; double d = q(s, .5); printf("%s[%.1f,%.2f]", first ? "" : ",", when, ADDS / d / 1e3); first = 0; }
	printf("]}\n"); return 0;
}
