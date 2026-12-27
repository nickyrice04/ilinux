// SPDX-License-Identifier: MIT
/*
 * eyelinux-clockd: CPU ceilings and fan assist for the J716c, in one loop.
 *
 * The CPU may use its full range. Heat pulls the ceiling down, at a point the power profile
 * chooses. The kernel's schedutil governor still picks every actual frequency.
 *
 * decide() and fan_decide() are ports of the iLinux thermal manager that passed all six load
 * stages on this machine on 2026-12-03. test_clockd.py checks them against that program.
 *
 * Kept from the programs this replaces:
 *   /run/ilinux-cpu/thermal.json   state, once a second
 *   /run/ilinux-cpu/request        a write is an explicit request (sudo ilinux-cpu N) and wins
 *   /var/lib/eyelinux-cpu/mode     'S' holds the safe ceiling, anything else is automatic
 *   /var/lib/eyelinux-cpu/inhibit  while another program locks it, the safe ceiling is held
 *   /run/eyelinux-cpu/status       short state for eyelinux-status and the lock clients
 * Whatever ends this program, the unit runs --restore-safe.
 *
 * Next kernels: the profiles apply only on a kernel and machine this program was checked against
 * (KERNELS, unfamiliar()). On anything else it holds the safe ceiling and says why. Where the kernel has a
 * heat limit of its own for the CPU (79 and 100: 100 C), the profiles steer just under it (yield_to_kernel()).
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/inotify.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/sysmacros.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define SAFE_KHZ 2100000L
#define CHAT_KHZ 2964000L
#define FLOOR_KHZ 1344000L
#define FULL_KHZ 99999999L
#define MAXP 8
#define MAXF 64
#define MAXL 128
#define FAN_WRITE_STEP 10
#ifndef SETTLE_S /* a test build is less patient */
#define SETTLE_S 20 /* drivers may still be loading; say nothing until then */
#endif
#define FAN_RENEW_S 45.0 /* the kernel drops a fan target not repeated within 120 s */

struct cfg {
	double high, low, hard, raise_s, hold_s;
	double engage, setpoint, gain, rise, fall, release, release_s, most;
};
/* The safe ceiling and the hard limit use the qualified values. */
#define RULE(h, l, eng, set, rel, m) { .high = h, .low = l, .hard = 110, .raise_s = 3, .hold_s = 10, \
	.engage = eng, .setpoint = set, .gain = 40, .rise = 300, .fall = 50, .release = rel, .release_s = 30, .most = m }
#define LIMITS(h, l) RULE(h, l, 92, 100, 85, 1)
/* Balanced: start the fans a little earlier and keep them below about half speed, unless at the hard limit. */
#define QUIET(h, l) RULE(h, l, 86, 90, 80, .5)

struct policy { const char *name; long khz; struct cfg c; int hint; };
enum { P_SAVE, P_BAL, P_PERF };
static const struct policy TABLE[2][3] = {
	/* battery */
	{ { "power saver, battery", SAFE_KHZ, LIMITS(106, 102), 0 },
	  { "balanced, battery", 3696000, LIMITS(80, 76), 50 },
	  { "performance, battery", FULL_KHZ, LIMITS(92, 88), 100 } },
	/* AC */
	{ { "power saver", SAFE_KHZ, LIMITS(106, 102), 0 },
	  { "balanced", FULL_KHZ, QUIET(95, 91), 100 },
	  { "performance", FULL_KHZ, LIMITS(104, 100), 100 } }, /* settles at 102 C, as macOS does */
};
static const struct policy SAFE = { "safe", SAFE_KHZ, LIMITS(106, 102), 0 };

/* ---- decisions, no I/O ------------------------------------------------------------------- */

enum ev { E_NONE, E_LOST, E_HARD, E_DOWN, E_UP, E_COUNT };

struct ctl { long cap; int cool; double hold; double aim, prev, due, held, hot; int stuck; };

/*
 * One second of control. t is NAN when the sensor stopped answering. With fast, a cool chip goes
 * straight to the allowed ceiling instead of two steps a second, and a large overshoot is cut at once.
 */
enum ev decide(double t, struct ctl *s, long requested, const long *lad, int n,
	       const struct cfg *c, double now, bool fast)
{
	long safe = lad[0], allowed = lad[0], target;
	int i, idx = 0;
	enum ev e = E_NONE;

	for (i = 0; i < n; i++) {
		if (lad[i] <= SAFE_KHZ) safe = lad[i];
		if (lad[i] <= requested) allowed = lad[i];
		if (lad[i] <= s->cap) idx = i;
	}
	if (isnan(t)) {
		target = s->cap < safe ? s->cap : safe; s->cool = 0; e = E_LOST;
	} else if (t >= c->hard) {
		target = s->cap < safe ? s->cap : safe; s->cool = 0; s->hold = now + c->hold_s; e = E_HARD;
	} else if (t >= c->high) {
		/* fast: well over the limit, drop one step for each degree, so a sudden load overshoots less */
		int d = idx - (t < c->high + 2 ? 1 : fast ? (int)(t - c->high) : 2);
		target = lad[d < 0 ? 0 : d]; s->cool = 0;
		if (target < s->cap) e = E_DOWN;
	} else if (t <= c->low && now >= s->hold) {
		bool cold = t <= c->low - 15;
		s->cool++; target = s->cap;
		if (s->cool >= (cold ? 1 : c->raise_s)) {
			int last = idx + (cold ? (fast ? n : 2) : 1), up = -1;
			for (i = idx + 1; i < n && i <= last; i++) if (lad[i] <= allowed) up = i;
			if (up >= 0) { target = lad[up]; s->cool = 0; e = E_UP; }
		}
	} else {
		target = s->cap; s->cool = 0;
	}
	s->cap = target < allowed ? target : allowed;
	return e;
}

/*
 * Heat control above the safe ceiling, once a second. A change of clock takes about 1.75 s to reach the
 * reading (work/fitdelay.py). So steer where the hot spot is heading, not where it is: the reading, plus
 * LEAD times its last change, plus DUE degrees for each GHz of the last step, which cannot show yet. Reacting to the reading alone cut again every second
 * while old heat was still arriving, fell to 1.3 GHz and then jumped back to full, over and over.
 * Never goes below the safe ceiling unless that has failed to cool the chip for STUCK_S seconds.
 */
#ifdef CLOCKD_LIB
double steer_k[7] = { 16000, 2.2, 32, 200, 50, 5, 30 };
#else
static const double steer_k[7] = { 16000, 2.2, 32, 200, 50, 5, 30 };
#endif
#define GAIN steer_k[0]	/* kHz for each degree */
#define LEAD steer_k[1]
#define DUE steer_k[2]
#define ABOVE steer_k[3]	/* after a pause, resume this many MHz above the clock last held... */
#define CLIMB steer_k[4]	/* ...and climb this many MHz a second back to full, */
#define SOONER steer_k[5]	/* faster the longer the chip stays cool */
#define WORST steer_k[6]	/* expect at most this many degrees over the limit: one jump is not a trend */
#define STUCK_S 5
enum ev steer(double t, struct ctl *s, long requested, const long *lad, int n, const struct cfg *c, double now)
{
	long safe = lad[0], allowed = lad[0], was = s->cap, cap = lad[0];
	double rise = isnan(s->prev) || s->prev <= 0 ? 0 : t - s->prev, d, quiet = now - s->hot;
	double back = s->held + 1000 * (ABOVE + CLIMB * quiet + SOONER * quiet * quiet);
	int i;

	for (i = 0; i < n; i++) {
		if (lad[i] <= SAFE_KHZ) safe = lad[i];
		if (lad[i] <= requested) allowed = lad[i];
	}
	s->prev = t; s->cool = 0;
	/* Something else moved the ceiling since the last pass: start from there. */
	for (i = 0; i < n; i++) if (lad[i] <= s->aim) cap = lad[i];
	if (cap != s->cap) s->aim = s->cap;

	if (isnan(t) || t >= c->hard) {
		if (s->cap > safe) s->cap = safe;
		s->aim = s->cap; s->stuck = 0;
		if (isnan(t)) return E_LOST;
		s->held = fmax(safe, fmin(s->held > 0 ? s->held : was, .8 * was)); s->hot = now;
		s->hold = now + c->hold_s; return E_HARD;
	}
	if (s->aim <= safe && t >= c->high) {
		/* Already at the safe ceiling: wait for it to work, then step down slowly. */
		if (++s->stuck >= STUCK_S && rise > -1) {
			for (i = n - 1; i > 0 && lad[i] >= s->cap; i--) ;
			s->aim = lad[i]; s->stuck = STUCK_S - 3;
		}
	} else {
		s->stuck = 0;
		d = -GAIN * (fmin(t + LEAD * rise + DUE * s->due / 1e6, c->high + WORST) - (c->high + c->low) / 2);
		if (d > 0 && (t >= c->high || now < s->hold)) d = 0;
		s->aim = fmax(s->aim < safe ? s->aim : safe, s->aim + d);
		/* Cold: the load is gone. Full again, or near the clock last held if that was a moment ago. */
		if (t <= c->low - 15 && now >= s->hold) s->aim = s->held > 0 ? back : allowed;
	}
	if (t >= c->low - 15) { s->held = s->held > 0 ? fmax(safe, s->held + .3 * (s->aim - s->held)) : allowed; s->hot = now; }
	else if (back >= allowed) s->held = 0;
	if (s->aim > allowed) s->aim = allowed;
	for (cap = lad[0], i = 0; i < n; i++) if (lad[i] <= s->aim) cap = lad[i];
	s->cap = cap; s->due = cap - was;
	return cap < was ? E_DOWN : cap > was ? E_UP : E_NONE;
}

/*
 * The full-speed hint is for work that starts after a pause. A group that has been busy for STEADY_S seconds
 * without one (a call, a video, a build) gains nothing from it: the governor has long seen the load. It only
 * costs power, 3.9 W in a 1080p AV1 call (camera/README.md). Relax it then, and restore it once the group rests.
 */
#define STEADY_CORES .20
#define REST_CORES .10
#define STEADY_S 5
#define REST_S 2
struct pace { int busy, rest; bool steady; };
bool pace(struct pace *p, double cores)
{
	p->busy = cores >= STEADY_CORES ? p->busy + 1 : 0;
	p->rest = cores < REST_CORES ? p->rest + 1 : 0;
	if (p->busy >= STEADY_S) p->steady = true;
	if (p->rest >= REST_S) p->steady = false;
	return p->steady;
}

enum fe { F_NONE, F_SENSOR, F_ENGAGE, F_RELEASE };
struct fan { bool on; double level; int calm; double floor; };

enum fe fan_decide(double t, struct fan *f, const struct cfg *c, const int *lo, const int *hi, const int *rpm, int n)
{
	double lowest = 0, rate;
	int i;

	for (i = 0; i < n; i++) lowest = fmax(lowest, (double)lo[i] / hi[i]);
	if (isnan(t)) { bool was = f->on; *f = (struct fan){0}; return was ? F_SENSOR : F_NONE; }
	if (!f->on) {
		if (t < c->engage) { *f = (struct fan){0}; return F_NONE; }
		for (i = 0; i < n; i++) lowest = fmax(lowest, (double)rpm[i] / hi[i]);
		f->floor = fmin(1, lowest); f->level = t >= c->hard ? 1 : f->floor; f->calm = 0; f->on = true;
		return F_ENGAGE;
	}
	rate = fmax(-c->fall, fmin(c->rise, c->gain * (t - c->setpoint)));
	f->level = fmin(fmax(c->most, f->floor), fmax(f->floor, f->level + rate / hi[0]));
	if (t >= c->hard) f->level = 1;
	f->calm = t < c->release ? f->calm + 1 : 0;
	if (f->calm >= c->release_s && f->level <= f->floor + 1e-9) { *f = (struct fan){0}; return F_RELEASE; }
	return F_NONE;
}

/* A screen that is off on battery can mean a closed lid in a bag: stay at the safe ceiling. */
const struct policy *choose(bool ac, bool lit, char profile)
{
	if (!ac && !lit) return &SAFE;
	return &TABLE[ac][profile == 'l' ? P_SAVE : profile == 'p' ? P_PERF : P_BAL];
}

/*
 * 79 and 100 slow the CPU by themselves from 100 C. They take another step whenever they see more than 101 C and rising,
 * and give steps back only below 97 C. Steering for 102 C, as on 58, would leave the kernel holding the clocks
 * for the whole of a long job. So steer for one degree under its limit: in the heat model that is as fast
 * (3.90 against 3.89 GHz) and the kernel almost never has to act. trip is 0 on a kernel without a limit (58),
 * which changes nothing.
 */
struct cfg yield_to_kernel(struct cfg c, double trip)
{
	double over = trip > 0 ? c.high - (trip + 1) : 0;
	if (over <= 0) return c;
	c.high -= over; c.low -= over; c.setpoint = fmin(c.setpoint, c.low);
	return c;
}

/* What the machine showed at the last look, and whether that is a combination this program knows. trip: 0 when none was found. */
#define TOP_M 4380000L
#define TOP_P 4608000L
struct seen { const char *release; int policies, others, strange, sensors, fans; double trip; };
/* The releases checked, and the CPU heat limit each kernel is known to have. */
static const struct { const char *release; double trip; } KERNELS[] = {
	{ "7.3.0-1-58-ARCH", 0 }, { "7.3.0-1-79-ARCH", 100 }, { "7.3.0-1-79-clk1-ARCH", 100 },
	{ "7.3.0-1-100-ARCH", 100 },
};
#define LOWEST_TRIP 90
static size_t kernel(const char *name)
{
	size_t k = 0;
	while (k < sizeof KERNELS / sizeof *KERNELS && strcmp(KERNELS[k].release, name)) k++;
	return k;
}
const char *unfamiliar(const struct seen *m)
{
	if (kernel(m->release) == sizeof KERNELS / sizeof *KERNELS) return "unknown kernel";
	if (m->policies != 3 || m->others || m->strange) return "unknown CPU clocks";
	if (m->sensors != 1) return m->sensors ? "more than one hot spot sensor" : "no hot spot sensor";
	if (m->fans != 2) return "unknown fans";
	if (m->trip && m->trip < LOWEST_TRIP) return "unknown kernel heat limit";
	return 0;
}
/* The kernel's own limit: what it shows, else what this release is known to have. */
double kernel_trip(const struct seen *m)
{
	size_t k = kernel(m->release);
	return m->trip ? m->trip : k < sizeof KERNELS / sizeof *KERNELS ? KERNELS[k].trip : 0;
}

#ifndef CLOCKD_LIB
/* ---- machine ----------------------------------------------------------------------------- */

#define CPUFREQ "/sys/devices/system/cpu/cpufreq"
#define REQUEST "/run/ilinux-cpu/request"
#define STATE "/run/ilinux-cpu/thermal.json"
#define STATUS "/run/eyelinux-cpu/status"
#define MODE "/var/lib/eyelinux-cpu/mode"
#define INHIBIT "/var/lib/eyelinux-cpu/inhibit"
#define PROFILE "/sys/class/platform-profile/platform-profile-0/profile"
#ifndef AC /* tests can stand in for the charger */
#define AC "/sys/class/power_supply/macsmc-ac/online"
#endif
#define PANEL "/sys/class/backlight/apple-panel-bl/actual_brightness"

static const char *EV[] = { "", "sensor-lost", "hard", "down", "up" };
static struct { char dir[128]; long f[MAXF]; int n; } pol[MAXP];
static int npol, nlad, nfan;
static long lad[MAXL];
static char sensor[160], fanp[4][160];
static int written[4];
static double sent[4];
static volatile sig_atomic_t stopping;
static struct seen seen;
static char release[80];

static double mono(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static double boot(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }

static int get(const char *path, char *b, size_t n)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC | O_NONBLOCK);
	ssize_t r;
	if (fd < 0) return -1;
	r = read(fd, b, n - 1); close(fd);
	if (r < 0) return -1;
	while (r && (b[r - 1] == '\n' || b[r - 1] == ' ')) r--;
	b[r] = 0; return r;
}
static bool num(const char *path, long *v)
{
	char b[64], *e;
	if (get(path, b, sizeof b) <= 0) return false;
	errno = 0; *v = strtol(b, &e, 10); return !errno && !*e;
}
static int put(const char *path, const char *fmt, ...)
{
	char b[4096]; va_list a; int n, fd, r;
	va_start(a, fmt); n = vsnprintf(b, sizeof b, fmt, a); va_end(a);
	fd = open(path, O_WRONLY | O_CLOEXEC | O_TRUNC); if (fd < 0) return -1;
	r = write(fd, b, n) == n ? 0 : -1; close(fd); return r;
}
/* Readers of /run files must never see half a file. */
static void publish(const char *path, const char *b)
{
	char tmp[160]; int fd;
	snprintf(tmp, sizeof tmp, "%s.tmp", path);
	fd = open(tmp, O_WRONLY | O_CREAT | O_TRUNC | O_CLOEXEC | O_NOFOLLOW, 0644);
	if (fd < 0) return;
	if (write(fd, b, strlen(b)) == (ssize_t)strlen(b)) rename(tmp, path);
	close(fd);
}
static void notify(const char *msg)
{
	const char *p = getenv("NOTIFY_SOCKET"); struct sockaddr_un a = { .sun_family = AF_UNIX }; size_t n; int fd;
	if (!p || (n = strlen(p)) >= sizeof a.sun_path) return;
	memcpy(a.sun_path, p, n); if (*p == '@') a.sun_path[0] = 0;
	fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_CLOEXEC, 0); if (fd < 0) return;
	sendto(fd, msg, strlen(msg), MSG_NOSIGNAL, (void *)&a, offsetof(struct sockaddr_un, sun_path) + n); close(fd);
}
static int cmp(const void *a, const void *b) { long x = *(long *)a, y = *(long *)b; return (x > y) - (x < y); }

static bool scan(void)
{
	glob_t g; char b[1024], p[256], *w, *save; long v; size_t i; int k;

	npol = nlad = nfan = 0; *sensor = 0;
	if (!*release && get("/proc/sys/kernel/osrelease", release, sizeof release) <= 0) strcpy(release, "?");
	seen = (struct seen){ .release = release };
	if (!glob(CPUFREQ "/policy*", 0, 0, &g)) for (i = 0; i < g.gl_pathc && npol < MAXP; i++) {
		pol[npol].n = 0; snprintf(pol[npol].dir, sizeof pol[0].dir, "%s", g.gl_pathv[i]);
		snprintf(p, sizeof p, "%s/scaling_available_frequencies", g.gl_pathv[i]);
		if (get(p, b, sizeof b) > 0) for (w = strtok_r(b, " ", &save); w; w = strtok_r(0, " ", &save))
			if (pol[npol].n < MAXF - 1) pol[npol].f[pol[npol].n++] = atol(w);
		snprintf(p, sizeof p, "%s/cpuinfo_max_freq", g.gl_pathv[i]);
		if (num(p, &v)) pol[npol].f[pol[npol].n++] = v; else v = 0;
		if (v != TOP_M && v != TOP_P) seen.strange++;
		snprintf(p, sizeof p, "%s/scaling_driver", g.gl_pathv[i]);
		if (get(p, b, sizeof b) <= 0 || strcmp(b, "apple-cpufreq")) seen.others++;
		if (pol[npol].n) npol++;
	}
	globfree(&g);
	for (k = 0; k < npol; k++) for (i = 0; i < (size_t)pol[k].n; i++)
		if (pol[k].f[i] >= FLOOR_KHZ && nlad < MAXL) lad[nlad++] = pol[k].f[i];
	qsort(lad, nlad, sizeof *lad, cmp);
	for (i = k = 0; (int)i < nlad; i++) if (!k || lad[i] != lad[k - 1]) lad[k++] = lad[i];
	nlad = k;
	if (!glob("/sys/class/hwmon/hwmon*/temp*_label", 0, 0, &g)) for (i = 0; i < g.gl_pathc; i++)
		if (get(g.gl_pathv[i], b, sizeof b) > 0 && strcasestr(b, "TCMb")) {
			/* The plain name wins over a label that only contains it. */
			if (!seen.sensors++ || !strcmp(b, "TCMb")) snprintf(sensor, sizeof sensor, "%.*sinput", (int)strlen(g.gl_pathv[i]) - 5, g.gl_pathv[i]);
		}
	globfree(&g);
	/* The lowest temperature at which the kernel slows the CPU: a zone with a passive trip tied to a CPU cooling device. */
	if (!glob("/sys/class/thermal/thermal_zone*/cdev*/type", 0, 0, &g)) for (i = 0; i < g.gl_pathc; i++) {
		char *end; long trip;
		if (get(g.gl_pathv[i], b, sizeof b) <= 0 || strncmp(b, "cpufreq-", 8)) continue;
		snprintf(p, sizeof p, "%.*s", (int)(strlen(g.gl_pathv[i]) - 5), g.gl_pathv[i]);
		end = p + strlen(p); snprintf(end, p + sizeof p - end, "_trip_point");
		if (!num(p, &trip) || trip < 0) continue;
		end = strstr(p, "/cdev"); snprintf(end, p + sizeof p - end, "/trip_point_%ld_temp", trip);
		if (num(p, &v) && v > 0 && (!seen.trip || v / 1000.0 < seen.trip)) seen.trip = v / 1000.0;
	}
	globfree(&g);
	if (!glob("/sys/class/hwmon/hwmon*/fan*_target", 0, 0, &g)) for (i = 0; i < g.gl_pathc && nfan < 4; i++) {
		struct stat st;
		if (!stat(g.gl_pathv[i], &st) && st.st_mode & 0200)
			snprintf(fanp[nfan++], sizeof fanp[0], "%.*s", (int)strlen(g.gl_pathv[i]) - 7, g.gl_pathv[i]);
	}
	globfree(&g);
	seen.policies = npol; seen.fans = nfan;
	return npol && *sensor;
}

static void apply(long cap)
{
	char p[256]; long now; int k, i;
	for (k = 0; k < npol; k++) {
		long best = pol[k].f[0];
		for (i = 0; i < pol[k].n; i++) if (pol[k].f[i] <= cap && pol[k].f[i] > best) best = pol[k].f[i];
		snprintf(p, sizeof p, "%s/scaling_max_freq", pol[k].dir);
		if (!num(p, &now) || now != best) put(p, "%ld", best);
	}
}
static void release_fans(void)
{
	char p[200]; int i;
	for (i = 0; i < nfan; i++) { snprintf(p, sizeof p, "%.159s_target", fanp[i]); put(p, "0"); written[i] = 0; }
}
/*
 * After a pause the governor starts near 1.3 GHz and climbs with load, so a 14 ms screen update takes 40.
 * A minimum-utilization hint starts it at full speed. user.slice is the gate: a group's hint counts only
 * up to its parent's. The groups below it opt in once, except background.slice.
 * Measured: full strength, 48 ms to 15, constant scrolling costs 11 to 25% more power. Half, 48 to 25, 4% more.
 */
#define USLICE "/sys/fs/cgroup/user.slice"
#define RELAXED 50 /* percent of the usual hint while steadily busy */
struct group { char path[256]; long long used; double at; struct pace p; bool seen; };
static struct group groups[24];

/* Is this app group steadily busy? Judged once a second from its own processor time. */
static bool steady(const char *file, bool tick)
{
	char path[256], b[64]; const char *end = strrchr(file, '/'); struct group *g = 0, *spare = 0; size_t i; long long used; double now = mono();
	snprintf(path, sizeof path, "%.*s", (int)(end - file), file);
	for (i = 0; i < sizeof groups / sizeof *groups; i++) {
		if (!strcmp(groups[i].path, path)) { g = &groups[i]; break; }
		if (!*groups[i].path || now - groups[i].at > 60) spare = &groups[i];
	}
	if (!g) { if (!spare) return false; *spare = (struct group){ .at = 0 }; g = spare; strcpy(g->path, path); }
	if (!tick) return g->p.steady;
	{ char f[288]; snprintf(f, sizeof f, "%s/cpu.stat", path); if (get(f, b, sizeof b) <= 0 || sscanf(b, "usage_usec %lld", &used) != 1) return false; }
	if (g->seen && now - g->at > .5 && now - g->at < 5) pace(&g->p, (used - g->used) / 1e6 / (now - g->at));
	else if (g->seen && now - g->at <= .5) return g->p.steady;
	else g->p = (struct pace){ 0 };
	g->used = used; g->at = now; g->seen = true;
	return g->p.steady;
}

static void hint(int percent, int ino, bool tick)
{
	static const char *in[] = { "", "/user-*.slice", "/user-*.slice/*.scope", "/user-*.slice/user@*.service", "/user-*.slice/user@*.service/*.slice",
		"/user-*.slice/user@*.service/app.slice/*", "/user-*.slice/user@*.service/app.slice/*/*" };
	enum { SLICES = 4 }; /* the entry above that lists the app groups */
	char b[32], want[16], p[512]; size_t i, k; glob_t g;

	if (percent >= 100) strcpy(want, "max"); else snprintf(want, sizeof want, "%d.00", percent);
	if (get(USLICE "/cpu.uclamp.min", b, sizeof b) > 0 && strcmp(b, want)) put(USLICE "/cpu.uclamp.min", "%s", want);
	if (!percent) return;
	for (k = 1; k < sizeof in / sizeof *in; k++) {
		snprintf(p, sizeof p, USLICE "%s/cpu.uclamp.min", in[k]);
		if (glob(p, 0, 0, &g)) continue;
		for (i = 0; i < g.gl_pathc; i++) {
			const char *q = g.gl_pathv[i], *mine = "max"; char less[16];
			if (strstr(q, "/background.slice/") || get(q, b, sizeof b) <= 0) continue;
			/* The desktop itself draws every frame, so it keeps the full hint. */
			if (k == SLICES && !strstr(q, "/session.slice/") && steady(q, tick)) { snprintf(less, sizeof less, "%d.00", percent * RELAXED / 100); mine = less; }
			if (strcmp(b, mine)) put(q, "%s", mine);
		}
		globfree(&g);
	}
	/* A newly opened app is a new group. Adding the same watch again changes nothing. */
	if (ino >= 0 && !glob(USLICE "/user-*.slice/user@*.service/app.slice", 0, 0, &g)) {
		for (i = 0; i < g.gl_pathc; i++) inotify_add_watch(ino, g.gl_pathv[i], IN_CREATE | IN_ONLYDIR);
		globfree(&g);
	}
}
static int restore_safe(void) { hint(0, -1, false); scan(); if (npol) apply(SAFE_KHZ); release_fans(); return 0; }

/*
 * A terminal chat keeps its session lock while it waits for typing, but gives up the inhibit lock.
 * It then checks that the ceiling is one it knows (2964 MHz) and exits otherwise. /proc/locks
 * shows the lock without taking part in it.
 */
static bool chat_waiting(void)
{
	glob_t g; struct stat st; char line[256], key[64]; bool held = false; size_t i; FILE *fp;
	if (glob("/run/user/*/eyelinux-v10.lock", 0, 0, &g)) return false;
	for (i = 0; i < g.gl_pathc && !held; i++) {
		if (lstat(g.gl_pathv[i], &st) || !S_ISREG(st.st_mode) || !(fp = fopen("/proc/locks", "re"))) continue;
		snprintf(key, sizeof key, " %02x:%02x:%lu ", major(st.st_dev), minor(st.st_dev), (unsigned long)st.st_ino);
		while (fgets(line, sizeof line, fp)) if (strstr(line, "FLOCK") && strstr(line, key)) held = true;
		fclose(fp);
	}
	globfree(&g); return held;
}

static long stamp(const char *p) { struct stat s; return stat(p, &s) ? -1 : s.st_mtim.tv_sec * 1000000000L + s.st_mtim.tv_nsec; }
static void on_term(int s) { (void)s; stopping = 1; }

int main(int argc, char **argv)
{
	struct ctl s = { .cap = SAFE_KHZ };
	struct fan f = { 0 };
	const struct policy *want = &SAFE, *shown = 0;
	enum ev was = E_NONE; unsigned events[E_COUNT] = { 0 }, trims = 0, engaged = 0, releases = 0;
	long token, tokmt, modemt; int misses = 0, ino, lk, i; double last = NAN, scanned; char mode = 'H';
	bool override = false, was_locked = false, fans_ok = true, ready = false; char prev_status[256] = "";
	const char *odd = 0, *said = 0; double began = mono(); bool settled;
	struct sigaction sa = { .sa_handler = on_term };

	if (geteuid()) { fprintf(stderr, "run as root\n"); return 1; }
	if (argc == 2 && !strcmp(argv[1], "--restore-safe")) return restore_safe();
	setvbuf(stdout, 0, _IOLBF, 0);
	sigaction(SIGTERM, &sa, 0); sigaction(SIGINT, &sa, 0);
	mkdir("/run/ilinux-cpu", 0755);
	if (access(REQUEST, F_OK)) publish(REQUEST, "2100000\n");
	if (!num(REQUEST, &token)) token = SAFE_KHZ;
	tokmt = stamp(REQUEST); modemt = stamp(MODE);
	override = token != SAFE_KHZ;
	lk = open(INHIBIT, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
	ino = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
	inotify_add_watch(ino, REQUEST, IN_CLOSE_WRITE); inotify_add_watch(ino, MODE, IN_CLOSE_WRITE);
	inotify_add_watch(ino, INHIBIT, IN_OPEN | IN_CLOSE);
	scan(); scanned = mono();
	apply(SAFE_KHZ);

	/* tick: the once-a-second pass. An early pass only re-reads the controls and can only lower. */
	bool tick = true;
	for (double next = mono(); !stopping;) {
		char b[2048], prof[32] = "", fl[160], tg[64]; long raw, v; double t = NAN, judged, now = mono(); bool ac, lit, locked = false;
		enum ev e; int lo[4], hi[4], rpm[4] = { 0 }, n;
		const char *state;

		/* Drivers can appear after this program. Look again while something is missing, and once a minute if it stays so. */
		if ((!npol || !*sensor || misses >= 3 || odd) && now - scanned >= (odd && *sensor && misses < 3 && now - began > 120 ? 60 : 5)) { scan(); scanned = now; }
		odd = unfamiliar(&seen);
		settled = now - began > SETTLE_S;
		if (settled && odd != said) { printf("%s: %s\n", release, odd ? odd : "known again"); said = odd; }
		if (*sensor && num(sensor, &raw)) { t = last = raw / 1000.0; misses = 0; if (t <= 1 || t >= 130) t = last = NAN; }
		else misses += tick;
		judged = !isnan(t) ? t : misses < 3 ? last : NAN;
		ac = num(AC, &v) && v == 1; lit = num(PANEL, &v) && v > 0;
		get(PROFILE, prof, sizeof prof);

		if (lk >= 0) { if (flock(lk, LOCK_EX | LOCK_NB)) locked = errno == EWOULDBLOCK; else flock(lk, LOCK_UN); }
		if (stamp(REQUEST) != tokmt && num(REQUEST, &v)) {
			/* ilinux-cpu spoke. Changes made under the lock end with it once back at the safe value. */
			token = v; tokmt = stamp(REQUEST); override = !(locked || was_locked) || v != SAFE_KHZ;
		}
		if (was_locked && !locked && token == SAFE_KHZ) override = false;
		was_locked = locked;
		if (stamp(MODE) != modemt) { modemt = stamp(MODE); if (override) { override = false; put(REQUEST, "2100000\n"); token = SAFE_KHZ; tokmt = stamp(REQUEST); } }
		if (get(MODE, b, sizeof b) == 1) mode = *b;

		want = choose(ac, lit, *prof); state = "ready"; /* a name older readers know */
		struct policy eff = *want;
		if (locked && token == SAFE_KHZ) { eff = SAFE; state = "inhibited"; }
		else if (locked || override) { eff = SAFE; eff.khz = token; state = "external control"; }
		else if (mode == 'S') { eff = SAFE; state = "stock selected"; }
		else if (eff.khz > CHAT_KHZ && chat_waiting()) { eff.khz = CHAT_KHZ; state = "work"; }
		if (!*sensor && eff.khz > SAFE_KHZ) eff.khz = SAFE_KHZ;
		/* Not even an explicit request lifts the safe ceiling on a machine this program does not know. */
		if (odd && eff.khz > SAFE_KHZ) { eff.khz = SAFE_KHZ; if (settled) { eff = SAFE; state = "stock selected"; } } /* a name older readers know */
		/* The safe ceiling keeps its qualified limits: chats and tests read a cut there as a fault. */
		if (eff.khz > SAFE_KHZ) eff.c = yield_to_kernel(eff.c, kernel_trip(&seen));

		n = nlad ? 1 : 0;
		if (n) {
			long before = s.cap;
			if (tick && eff.khz > SAFE_KHZ) e = steer(judged, &s, eff.khz, lad, nlad, &eff.c, now);
			else if (tick) { e = decide(judged, &s, eff.khz, lad, nlad, &eff.c, now, true); s.prev = judged; s.due = 0; }
			else { long top = lad[0]; for (i = 0; i < nlad; i++) if (lad[i] <= eff.khz) top = lad[i]; if (s.cap > top) s.cap = top; e = E_NONE; }
			apply(s.cap);
#ifndef NO_HINT /* test build: something else sets the hint */
			hint(eff.hint, ino, tick);
#endif
			/*
			 * Under a profile, heat setting the ceiling is routine: "trim". Inside a chat or benchmark
			 * that holds the lock, clocks are already safe, so the same step is a fault: "down". Those
			 * programs stop when they see one.
			 */
			if (e == E_DOWN && !strcmp(eff.name, want->name) && want != &SAFE) { if (!trims++) printf("trim: hotspot %.1f C, ceiling %ld -> %ld MHz (%s)\n", judged, before / 1000, s.cap / 1000, state); }
			else if (e) { events[e]++; if (e != E_UP && e != was) printf("%s: hotspot %.1f C, ceiling %ld -> %ld MHz (%s)\n", EV[e], judged, before / 1000, s.cap / 1000, state); }
			if (tick) was = e;
		}
		for (n = 0; n < nfan; n++) {
			char p[200]; long x[3]; snprintf(p, sizeof p, "%.159s_min", fanp[n]); if (!num(p, x)) break;
			snprintf(p, sizeof p, "%.159s_max", fanp[n]); if (!num(p, x + 1)) break;
			snprintf(p, sizeof p, "%.159s_input", fanp[n]); x[2] = 0; num(p, x + 2);
			if (x[0] <= 0 || x[1] < x[0]) break;
			lo[n] = x[0]; hi[n] = x[1]; rpm[n] = x[2];
		}
		if (!tick) ;
		else if (nfan && n == nfan && fans_ok) {
			enum fe fe = fan_decide(*sensor ? judged : NAN, &f, &eff.c, lo, hi, rpm, nfan);
			if (fe == F_ENGAGE) { engaged++; printf("fan assist engaged at %.1f C\n", judged); }
			if (fe == F_RELEASE || fe == F_SENSOR) { releases++; release_fans(); printf("fan assist released at %.1f C\n", judged); }
			for (i = 0; f.on && i < nfan; i++) {
				char p[200]; int r = lrint(fmin(hi[i], fmax(lo[i], f.level * hi[i])));
				if (abs(written[i] - r) < FAN_WRITE_STEP && now - sent[i] < FAN_RENEW_S) continue;
				snprintf(p, sizeof p, "%.159s_target", fanp[i]);
				if (put(p, "%d", r)) { printf("fan target refused, firmware keeps the fans\n"); release_fans(); f = (struct fan){0}; fans_ok = false; break; }
				written[i] = r; sent[i] = now;
			}
		} else if (f.on) { release_fans(); f = (struct fan){0}; }

		*fl = *tg = 0;
		for (i = 0; i < nfan; i++) sprintf(fl + strlen(fl), "%s%d", i ? ", " : "", rpm[i]);
		for (i = 0; f.on && i < nfan; i++) sprintf(tg + strlen(tg), "%s%d", i ? ", " : "", written[i]);
		{
			struct timespec w; char die[24] = "null", ev[200] = ""; clock_gettime(CLOCK_REALTIME, &w);
			if (!isnan(t)) snprintf(die, sizeof die, "%.3f", t);
			for (i = 1; i < E_COUNT; i++) if (events[i]) sprintf(ev + strlen(ev), "%s\"%s\": %u", *ev ? ", " : "", EV[i], events[i]);
			if (engaged) sprintf(ev + strlen(ev), "%s\"fan-engage\": %u", *ev ? ", " : "", engaged);
			if (releases) sprintf(ev + strlen(ev), "%s\"fan-release\": %u", *ev ? ", " : "", releases);
			if (trims) sprintf(ev + strlen(ev), "%s\"trim\": %u", *ev ? ", " : "", trims);
			snprintf(b, sizeof b, "{\"t\": %.1f, \"die_c\": %s, \"cap_khz\": %ld, \"requested_khz\": %ld, \"fans_rpm\": [%s], "
				"\"fan_assist\": {\"status\": \"%s\", \"engaged\": %s, \"level\": %.3f, \"targets_rpm\": [%s], \"engagements\": %u, \"fans\": [\"fan1\", \"fan2\"]}, "
				"\"events\": {%s}, \"sensor\": \"%s\", \"config\": {\"die_high_c\": %.1f, \"die_low_c\": %.1f, \"die_hard_c\": %.1f, \"raise_after_s\": 3, \"hard_hold_s\": 10, "
				"\"safe_mhz\": 2100, \"floor_mhz\": 1344, \"fan_assist\": true, \"fan_engage_c\": %.1f, \"fan_setpoint_c\": %.1f, \"fan_most\": %.2f, \"fan_gain_rpm_per_c\": 40.0, "
				"\"fan_rise_rpm_s\": 300.0, \"fan_fall_rpm_s\": 50.0, \"fan_release_c\": %.1f, \"fan_release_s\": 30}, \"policy\": \"%s\"}\n",
				w.tv_sec + w.tv_nsec / 1e9, die, s.cap, eff.khz, fl, !nfan ? "no settable fans" : !fans_ok ? "unavailable" : f.on ? "engaged" : "idle",
				f.on ? "true" : "false", f.level, tg, engaged, ev, sensor, eff.c.high, eff.c.low, eff.c.hard, eff.c.engage, eff.c.setpoint, eff.c.most, eff.c.release, want->name);
			publish(STATE, b);
		}
		snprintf(b, sizeof b, "{\"profile\": \"%c\", \"state\": \"%s\", \"policy\": \"%s\", \"request_khz\": %ld", mode, state, want->name, eff.khz);
		if (odd && settled) snprintf(b + strlen(b), sizeof b - strlen(b), ", \"unfamiliar\": \"%s\"", odd);
		if (strcmp(b, prev_status) || want != shown) {
			char full[320], msg[200]; strcpy(prev_status, b); shown = want;
			snprintf(full, sizeof full, "%.255s, \"since\": %.3f}\n", b, boot()); publish(STATUS, full);
			snprintf(msg, sizeof msg, "STATUS=%s (%s), up to %ld MHz, trims at %.0f C", want->name, state, (eff.khz > 4608000 ? 4608000 : eff.khz) / 1000, eff.c.high); notify(msg);
		}
		notify(ready ? "WATCHDOG=1" : "READY=1\nWATCHDOG=1"); ready = true;

		/* One pass a second. A control file or lock change is handled at once. */
		now = mono(); if (tick) { next += 1; if (next < now) next = now + 1; }
		tick = true;
		struct pollfd p = { .fd = ino, .events = POLLIN };
		double left = next - mono();
		if (left > 0 && poll(&p, 1, (int)ceil(left * 1000)) > 0) {
			char junk[4096]; struct timespec d = { 0, 15000000 }; nanosleep(&d, 0); /* let a client that opened the lock take it */
			while (read(ino, junk, sizeof junk) > 0) ;
			tick = mono() >= next;
		}
	}
	restore_safe(); printf("stopped: safe ceiling restored, fans back with the firmware\n");
	return 0;
}
#endif
