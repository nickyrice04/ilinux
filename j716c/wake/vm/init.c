/* Guest init: everything that could go wrong with lastwait, under load, in a machine that can be thrown away.
 * argv from the kernel command line: rounds=N (load and unload), quick=1 (only the basics, for the deliberately broken builds). */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <pthread.h>
#include <sched.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/eventfd.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#define P "/sys/module/lastwait/parameters/"
static int fails; static _Atomic int stop; static _Atomic long pings, worst_us, sleeps, late_us;
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void say(int ok, const char *f, ...) { va_list a; printf("T %s ", ok ? "ok  " : "FAIL"); va_start(a, f); vprintf(f, a); va_end(a); puts(""); fails += !ok; }
static int put(const char *p, const char *v) { int fd = open(p, O_WRONLY), r; if (fd < 0) return -errno; r = write(fd, v, strlen(v)) < 0 ? -errno : 0; close(fd); return r; }
static int set(const char *n, long v) { char p[96], b[24]; snprintf(p, sizeof p, P "%s", n); snprintf(b, sizeof b, "%ld", v); return put(p, b); }
static long get(const char *n) { char p[96], b[32] = ""; snprintf(p, sizeof p, P "%s", n); int fd = open(p, O_RDONLY); if (fd < 0) return -errno; if (read(fd, b, 31) < 0) b[0] = 0; close(fd); return atol(b); }
static long stat_of(const char *n) { char b[2048] = "", *l; int fd = open(P "stats", O_RDONLY); if (fd < 0) return -1; int k = read(fd, b, sizeof b - 1); close(fd); if (k <= 0) return -1; size_t z = strlen(n); for (l = strtok(b, "\n"); l; l = strtok(0, "\n")) if (!strncmp(l, n, z) && l[z] == ' ') return atol(l + z + 1); return -2; }
static int load(const char *args) { int fd = open("/m/lastwait.ko", O_RDONLY | O_CLOEXEC), r = syscall(SYS_finit_module, fd, args, 0) ? -errno : 0; close(fd); return r; }
static int drop(void) { return syscall(SYS_delete_module, "lastwait", O_NONBLOCK) ? -errno : 0; }
static void ms(double m) { struct timespec t = { (time_t)(m / 1e3), (long)(m * 1e6) % 1000000000 }; nanosleep(&t, 0); }
static void pin(int c) { cpu_set_t s; CPU_ZERO(&s); CPU_SET(c, &s); sched_setaffinity(0, sizeof s, &s); }
static void max_of(_Atomic long *m, long v) { long o = *m; while (v > o && !atomic_compare_exchange_weak(m, &o, v)) ; }

/* load: pairs that wake each other across CPUs with short pauses, and sleepers with short timers. Every round must complete. */
struct pair { int a, b, ca, cb; };
static void *left(void *z) { struct pair *p = z; uint64_t v; if (p->ca >= 0) pin(p->ca); while (!stop) { double t = now(); v = 1; if (write(p->b, &v, 8) != 8 || read(p->a, &v, 8) != 8) break; max_of(&worst_us, (now() - t) * 1e6); pings++; if (pings % 7 == 0) ms(.02 * (pings % 60)); } v = 1; if (write(p->b, &v, 8)) {} return 0; }
static void *right(void *z) { struct pair *p = z; uint64_t v; if (p->cb >= 0) pin(p->cb); while (read(p->b, &v, 8) == 8 && !stop) { ms(.03); v = 1; if (write(p->a, &v, 8) != 8) break; } v = 1; if (write(p->a, &v, 8)) {} return 0; }
static void *sleeper(void *z) { long i = (long)z; while (!stop) { double t = now(), w = .00005 * (1 + (i++ % 9)); ms(w * 1e3); max_of(&late_us, (now() - t - w) * 1e6); sleeps++; } return 0; }
static pthread_t th[16]; static struct pair pr[4]; static int nth;
static void begin(int pairs, int sleepers) { stop = 0; pings = worst_us = sleeps = late_us = 0; nth = 0; int n = sysconf(_SC_NPROCESSORS_ONLN); for (int i = 0; i < pairs; i++) { pr[i] = (struct pair){ eventfd(0, 0), eventfd(0, 0), i == 0 ? n - 1 : -1, i == 0 ? 0 : -1 }; pthread_create(&th[nth++], 0, left, &pr[i]); pthread_create(&th[nth++], 0, right, &pr[i]); } for (long i = 0; i < sleepers; i++) pthread_create(&th[nth++], 0, sleeper, (void *)(i * 5)); }
static void end(void) { stop = 1; for (int i = 0; i < nth; i++) pthread_join(th[i], 0); for (int i = 0; i < 4; i++) if (pr[i].a) close(pr[i].a), close(pr[i].b), pr[i].a = 0; }
static void show(const char *tag) { char b[2048] = ""; int fd = open(P "stats", O_RDONLY); if (fd < 0) return; if (read(fd, b, sizeof b - 1) < 0) b[0] = 0; close(fd); for (char *c = b; *c; c++) if (*c == '\n') *c = ' '; printf("T      %s: %s\n", tag, b); }

int main(void)
{
	char cmd[512] = "", b[256]; int rounds = 200, quick = 0, r, n; double t;
	setvbuf(stdout, 0, _IOLBF, 0); mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755); mount("proc", "/proc", "proc", 0, ""); mount("sysfs", "/sys", "sysfs", 0, ""); mount("devtmpfs", "/dev", "devtmpfs", 0, "");
	r = open("/dev/console", O_RDWR); if (r >= 0) { dup2(r, 0); dup2(r, 1); dup2(r, 2); }
	r = open("/proc/cmdline", O_RDONLY); if (read(r, cmd, sizeof cmd - 1) < 0) return 1; close(r); char *k = strstr(cmd, "rounds="); if (k) rounds = atoi(k + 7); quick = !!strstr(cmd, "quick=1"); n = sysconf(_SC_NPROCESSORS_ONLN);
	printf("\nT start, %d CPUs\n", n);

	r = load(""); say(!r, "load rc=%d", r); if (r) goto out;
	say(get("max_us") == 0, "off after loading"); begin(2, 2); ms(500); say(stat_of("waits") == 0 && stat_of("sleeps_under_10") == 0, "nothing counted while off");
	say(set("max_us", 101) == -EINVAL && set("near_us", 1001) == -EINVAL && set("scope", 2) == -EINVAL && set("need", 9) == -EINVAL && set("refill_ms", 1001) == -EINVAL, "too large values refused");
	set("refill_ms", 1000); set("near_us", 1000); set("dry", 1); set("max_us", 100); ms(1000); say(stat_of("waits") == 0 && stat_of("sleeps_under_10") + stat_of("sleeps_under_1000") > 0, "dry run counts sleeps and never waits"); set("dry", 0);
	for (int sc = 0; sc < 2; sc++) { set("scope", sc); long w0 = stat_of("waits"), o0 = stat_of("own"), x0 = stat_of("other"), u0 = stat_of("waited_us"); long p0 = pings; ms(quick ? 2000 : 4000); long w = stat_of("waits") - w0, u = stat_of("waited_us") - u0;
		say(w > 50 && stat_of("own") > o0, "scope %d: %ld waits, own %ld, other %ld, %ld us a wait, %ld round trips, slowest %ld us", sc, w, stat_of("own") - o0, stat_of("other") - x0, w ? u / w : 0, pings - p0, (long)worst_us); }
	show("after both scopes"); say(worst_us < 1500000 && late_us < 1500000, "no lost wake-up: slowest round trip %ld us, latest timer %ld us", (long)worst_us, (long)late_us);
	if (quick) { end(); goto unload; }
	set("max_us", 0); ms(50); long w0 = stat_of("waits"); ms(500); say(stat_of("waits") == w0, "off at once");
	set("scope", 0); set("bank_ms", 5); set("refill_ms", 5); set("max_us", 100); long u0 = stat_of("waited_us"), l0 = stat_of("useless_us"); t = now(); ms(4000); t = now() - t; long u = stat_of("waited_us") - u0, l = stat_of("useless_us") - l0;
	say(u + 3 * l <= 5000 + 5000 * t + 500 && u > 2000 && stat_of("account_empty") > 0, "time account: %ld us waited, %ld of it useless, in %.1f s with 5 ms at the start and 5 ms a second", u, l, t); set("bank_ms", 1000); set("refill_ms", 1000);
	set("for_s", 1); set("max_us", 60); say(get("max_us") == 60, "timed run on"); ms(1700); say(get("max_us") == 0, "switched itself off after 1 s"); set("for_s", 0);
	t = now(); int i = 0; while (now() - t < 15) { set("max_us", i % 3 ? 70 : 0); set("scope", i % 2); set("dry", i % 11 == 0); set("need", i % 5); i++; } say(1, "%d switches of all settings under load, %ld round trips, slowest %ld us", i, (long)pings, (long)worst_us);
	set("dry", 0); set("need", 1); set("scope", 0); set("max_us", 70); int hp = 0, bad = 0; t = now();
	while (now() - t < 30) for (int c = 1; c < n; c++) { snprintf(b, sizeof b, "/sys/devices/system/cpu/cpu%d/online", c); int x = put(b, "0"); if (hp % 5 == 0) set("scope", (hp / 5) % 2); int y = put(b, "1"); bad += x || y; hp++; }
	say(!bad && hp > 20, "%d CPUs taken away and brought back under load, %d errors", hp, bad); show("after hotplug");
	end();
	for (int m = 0; m < 2; m++) {	/* with a clock chip: really suspend to idle and be woken. Without: the kernel's own rehearsal, 5 s. */
		struct timespec b0, b1; int a, f; put("/sys/class/rtc/rtc0/wakealarm", "0"); a = put("/sys/class/rtc/rtc0/wakealarm", "+3"); int real = !a; put("/sys/power/pm_test", real ? "none" : "devices");
		clock_gettime(CLOCK_BOOTTIME, &b0); f = put("/sys/power/state", "freeze"); clock_gettime(CLOCK_BOOTTIME, &b1); put("/sys/power/pm_test", "none"); long w = stat_of("waits"); begin(2, 2); ms(1500); end(); double s = b1.tv_sec - b0.tv_sec + (b1.tv_nsec - b0.tv_nsec) / 1e9;
		say(!f && s > 1 && stat_of("waits") > w, "suspend to idle %s: result %d, %.1f s, waiting again afterwards", real ? "and woken by the clock chip" : "(kernel's rehearsal of it)", f, s); }
	begin(2, 3);
unload:
	r = drop(); say(!r, "unload rc=%d%s", r, quick ? "" : " under load"); if (quick) goto out;
	for (t = now(), i = 0, bad = 0; i < rounds && now() - t < 100; i++) { r = load(i % 2 ? "max_us=70 need=0 near_us=1000 refill_ms=1000" : "max_us=100 need=1 scope=1 near_us=1000 refill_ms=1000"); if (i % 4 == 0) ms(3); bad += r || drop(); }
	say(!bad && i >= rounds / 2, "%d loads and unloads under load, %d errors, %.0f ms each, slowest round trip %ld us", i, bad, (now() - t) * 1e3 / i, (long)worst_us);
	end(); say(worst_us < 1500000, "no lost wake-up in the whole run (%ld us)", (long)worst_us);
out:
	{ FILE *f = fopen("/proc/lockdep_stats", "r"); while (f && fgets(b, sizeof b, f)) if (strstr(b, "debug_locks:")) { b[strcspn(b, "\n")] = 0; say(!!strstr(b, " 1"), "lock checking still on at the end (%s)", b + strspn(b, " ")); } if (f) fclose(f); }
	r = open("/proc/sys/kernel/tainted", O_RDONLY); memset(b, 0, sizeof b); if (read(r, b, 20) > 0) b[strcspn(b, "\n")] = 0; close(r); printf("T taint %s\nT end fails=%d\n", b, fails); sync(); ms(300); reboot(LINUX_REBOOT_CMD_POWER_OFF); return 0;
}
