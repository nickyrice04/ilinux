/* Run the installed microphone plugin offline: 3 channels of float32 in on stdin, mono out on stdout. No audio device.
 * usage: micrun [block]    prints health, delay and processor time to stderr. */
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
typedef struct { const char *uri; void *(*inst)(const void *, double, const char *, const void *const *);
	void (*port)(void *, uint32_t, void *); void (*act)(void *); void (*run)(void *, uint32_t);
	void (*deact)(void *); void (*clean)(void *); const void *(*ext)(const char *); } D;
static double cpu(void) { struct timespec t; clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t); return t.tv_sec + t.tv_nsec / 1e9; }
int main(int c, char **v)
{
	int B = c > 1 ? atoi(v[1]) : 1024, n; long total = 0; double used = 0, worst = 0;
	void *so = dlopen("/usr/lib/lv2/sgv2.lv2/libsgv2_lv2.so", RTLD_NOW);
	if (!so) { fprintf(stderr, "%s\n", dlerror()); return 1; }
	const D *(*entry)(uint32_t) = (const D *(*)(uint32_t))dlsym(so, "lv2_descriptor"), *d = NULL;
	for (uint32_t i = 0; (d = entry(i)) && strcmp(d->uri, "https://aurora-silicon.org/lv2/sgv2#mic-3ch"); i++);
	if (!d) return 2;
	const void *const none[1] = { NULL };
	void *h = d->inst(d, 48000, "/usr/lib/lv2/sgv2.lv2/", none); if (!h) return 3;
	float *in = malloc(12 * B), *p[4], lat = -1, health = -1;
	for (int i = 0; i < 4; i++) { p[i] = calloc(B, 4); d->port(h, i, p[i]); }
	d->port(h, 4, &lat); d->port(h, 5, &health); if (d->act) d->act(h);
	while ((n = fread(in, 12, B, stdin)) > 0) {
		for (int i = 0; i < n; i++) for (int k = 0; k < 3; k++) p[k][i] = in[3 * i + k];
		double t = cpu(); d->run(h, n); t = cpu() - t; used += t; if (t > worst) worst = t;
		total += n; fwrite(p[3], 4, n, stdout);
	}
	fprintf(stderr, "{\"health\": %d, \"delay_frames\": %d, \"seconds\": %.2f, \"cpu_seconds\": %.4f, \"cores\": %.5f, \"worst_block_us\": %.1f, \"block\": %d}\n",
		(int)health, (int)lat, total / 48000.0, used, used / (total / 48000.0), worst * 1e6, B);
	if (d->deact) d->deact(h);
	d->clean(h); return health != 0;
}
