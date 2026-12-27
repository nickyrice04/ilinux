/* eyelinux-yieldd PROGRAMS [--test PART [BYTES]]: lets a build give way to the desktop. Runs as the user, without root. See README.md.
 *
 * Asleep until the kernel reports that threads waited for a processor for 100 ms within 2 s. Then it looks for a running build and
 *  1. asks the user's systemd to put it in its own scope in background.slice: weight 30 against 100, and no clock hint,
 *  2. gives its threads a 10 ms time slice. A waking desktop thread (2.8 ms) may then interrupt them at once. Children inherit both.
 * Once no compiler has run for about 5 s, everything still in the scope goes back to where it was, with a normal time slice.
 * It never starts, stops or wraps a build. If a step fails, the build runs on as it was.
 * --test PART [BYTES]: only look at groups whose path contains PART. With BYTES, ignore their memory limit and put this one on the new scope. */
#define _GNU_SOURCE
#include <ctype.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <sched.h>
#include <signal.h>
#include <spawn.h>
#include <stdarg.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/sysinfo.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
#define CG "/sys/fs/cgroup"
#define BACK "/background.slice/"
enum { MAXP = 32768, MAXN = 64, MAXH = 8, MINBUSY = 4, LONG_NS = 10000000, TICK_MS = 2000, QUIET = 3 };
struct proc { int pid, ppid, nice, threads, policy; unsigned long long start; char state; bool listed; };
struct held { int root; unsigned long long start; char from[400], scope[64]; int quiet; };
struct attr { unsigned size, policy; unsigned long long flags; int nice; unsigned prio; unsigned long long runtime, deadline, period; unsigned umin, umax; };
static struct proc P[MAXP]; static int np; static char names[MAXN][20]; static int nn; static struct held H[MAXH]; static int nh;
static char base[256]; static const char *only, *mem; static volatile sig_atomic_t quit; static long scans; extern char **environ;

static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1e3 + t.tv_nsec / 1e6; }
static void nap(int m) { struct timespec t = { 0, m * 1000000L }; nanosleep(&t, 0); }
static void say(const char *f, ...) { va_list a; va_start(a, f); vprintf(f, a); va_end(a); putchar('\n'); fflush(stdout); }
static int get(const char *path, char *b, int n) { int fd = open(path, O_RDONLY | O_CLOEXEC); if (fd < 0) return -1; int k = read(fd, b, n - 1); close(fd); if (k < 0) return -1; b[k] = 0; b[strcspn(b, "\n")] = 0; return k; }
static bool put(const char *dir, const char *file, const char *v) { char p[600]; snprintf(p, sizeof p, "%s/%s", dir, file); int fd = open(p, O_WRONLY | O_CLOEXEC); if (fd < 0) return false; bool ok = write(fd, v, strlen(v)) > 0; close(fd); return ok; }
static bool listed(const char *c) { for (int i = 0; i < nn; i++) { size_t l = strlen(names[i]); if (names[i][l - 1] == '*' ? !strncmp(c, names[i], l - 1) : !strcmp(c, names[i])) return true; } return false; }

/* one line of /proc/.../stat. The name may contain anything, so parse from the last bracket. */
static bool stat_line(int dir, const char *path, struct proc *p, bool mine)
{
	char b[700]; struct stat s; int fd = openat(dir, path, O_RDONLY | O_CLOEXEC); if (fd < 0) return false;
	if (mine && (fstat(fd, &s) || s.st_uid != getuid())) { close(fd); return false; }
	int k = read(fd, b, sizeof b - 1); close(fd); if (k <= 0) return false; b[k] = 0;
	char *o = strchr(b, '('), *c = strrchr(b, ')'); if (!o || !c) return false; *c = 0; p->pid = atoi(b); p->listed = listed(o + 1);
	int f = 3; for (char *w = strtok(c + 1, " "); w; w = strtok(0, " "), f++) switch (f) { case 3: p->state = *w; break; case 4: p->ppid = atoi(w); break; case 19: p->nice = atoi(w); break; case 20: p->threads = atoi(w); break; case 22: p->start = strtoull(w, 0, 10); break; case 41: p->policy = atoi(w); }
	return f > 41;
}
static int bypid(const void *a, const void *b) { return ((struct proc *)a)->pid - ((struct proc *)b)->pid; }
static struct proc *find(int pid) { struct proc k = { .pid = pid }; return bsearch(&k, P, np, sizeof *P, bypid); }
static void scan(void)
{
	DIR *d = opendir("/proc"); struct dirent *e; char f[300]; np = 0; scans++; if (!d) return;
	while ((e = readdir(d)) && np < MAXP) if (isdigit(*e->d_name)) { snprintf(f, sizeof f, "%s/stat", e->d_name); if (stat_line(dirfd(d), f, P + np, true)) np++; }
	closedir(d); qsort(P, np, sizeof *P, bypid);
}
static struct proc *top(struct proc *p) { struct proc *r = 0; for (int i = 0; p && i < 64; i++, p = find(p->ppid)) if (p->listed) r = p; return r; } /* the highest build program above p */
static int running(const struct proc *p)
{
	if (!p->listed) return 0;
	if (p->threads == 1) return p->state == 'R';
	char f[300]; snprintf(f, sizeof f, "/proc/%d/task", p->pid); DIR *d = opendir(f); struct dirent *e; struct proc t; int n = 0; if (!d) return 0;
	while ((e = readdir(d))) if (isdigit(*e->d_name)) { snprintf(f, sizeof f, "%s/stat", e->d_name); if (stat_line(dirfd(d), f, &t, false)) n += t.state == 'R'; }
	closedir(d); return n;
}
static bool group(int pid, char *b, int n) { char f[64], l[600]; snprintf(f, sizeof f, "/proc/%d/cgroup", pid); if (get(f, l, sizeof l) < 4 || strncmp(l, "0::", 3)) return false; snprintf(b, n, CG "%.570s", l + 3); return true; }

/* Leave alone whatever already has limits, a priority or a choice of processors of its own, and anything systemd or a container manages. */
static bool ours(const struct proc *p, const char *g)
{
	size_t l = strlen(base), n = strlen(g); if (strncmp(g, base, l) || g[l] != '/' || !strncmp(g + l, BACK, strlen(BACK)) || n < 6 || strcmp(g + n - 6, ".scope") || (only && !strstr(g, only))) return false;
	if (p->nice || p->policy) return false;
	cpu_set_t c; if (sched_getaffinity(p->pid, sizeof c, &c) || CPU_COUNT(&c) < get_nprocs()) return false;
	char a[64], b[64], f[700], d[400]; snprintf(f, sizeof f, "/proc/%d/ns/pid", p->pid); ssize_t x = readlink(f, a, 63), y = readlink("/proc/self/ns/pid", b, 63); if (x < 1 || x != y || memcmp(a, b, x)) return false;
	static const struct { const char *file, *want; bool leaf; } L[] = { { "memory.max", "max", 0 }, { "memory.high", "max", 0 }, { "cpu.max", "max", 0 }, { "cpu.uclamp.max", "max", 0 }, { "cpuset.cpus", "", 0 }, { "cpu.weight", "100", 1 }, { "cpu.idle", "0", 1 } };
	snprintf(d, sizeof d, "%s", g);
	for (bool leaf = true; strlen(d) > l; *strrchr(d, '/') = 0, leaf = false) for (size_t i = 0; i < sizeof L / sizeof *L; i++) {
		if ((L[i].leaf && !leaf) || (mem && !strncmp(L[i].file, "memory", 6))) continue;
		snprintf(f, sizeof f, "%s/%s", d, L[i].file); if (get(f, a, sizeof a) < 0) continue;       /* no such file: no such limit */
		if (!strcmp(L[i].file, "cpu.max") ? strncmp(a, "max", 3) : strcmp(a, L[i].want)) return false;
	}
	return true;
}
/* Set the time slice of every thread in a group and change nothing else about it. Repeat until no new thread turns up. */
static int slice(const char *dir, unsigned long long ns)
{
	char p[600], l[32]; static int seen[8192]; int n = 0; snprintf(p, sizeof p, "%s/cgroup.threads", dir);
	for (int r = 0, fresh = 1; r < 20 && fresh; r++) {
		FILE *f = fopen(p, "re"); if (!f) break; fresh = 0;
		while (fgets(l, sizeof l, f)) { int t = atoi(l), i; for (i = 0; i < n && seen[i] != t; i++) ; if (i < n || n == 8192) continue; seen[n++] = t; fresh = 1;
			struct attr a = { .size = sizeof a }; if (syscall(SYS_sched_getattr, t, &a, sizeof a, 0) || (a.policy != SCHED_OTHER && a.policy != SCHED_BATCH)) continue; a.flags &= 1; a.runtime = ns; a.deadline = a.period = 0; syscall(SYS_sched_setattr, t, &a, 0); }
		fclose(f);
	}
	return n;
}
static bool start(const char *scope, int pid) /* one process only: the call fails if any of them has ended meanwhile, and compilers end all the time */
{
	char n[12]; snprintf(n, sizeof n, "%d", pid); pid_t c; int st;
	const char *a[] = { "busctl", "--user", "--quiet", "call", "org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "StartTransientUnit", "ssa(sv)a(sa(sv))", scope, "fail", "5",
		"PIDs", "au", "1", n, "Slice", "s", "background.slice", "CollectMode", "s", "inactive-or-failed", "Description", "s", "A build that gives way to the desktop", "MemoryMax", "t", mem ? mem : "18446744073709551615" /* none */, "0", 0 };
	if (posix_spawnp(&c, "busctl", 0, 0, (char **)a, environ)) return false;
	while (waitpid(c, &st, 0) < 0 && errno == EINTR) ;
	return !st;
}
static int below(const struct proc *root, const char *from, int *pid, int max) /* root and its descendants that are still in the group "from" */
{
	int n = 0; char g[600];
	for (int i = 0; i < np && n < max; i++) { struct proc *q = P + i; for (int j = 0; q && q->pid != root->pid && j < 64; j++) q = find(q->ppid); if (q && group(P[i].pid, g, sizeof g) && !strcmp(g, from)) pid[n++] = P[i].pid; }
	return n;
}
static void take(struct proc r, const char *from)
{
	static int pid[4096]; struct held h = { .root = r.pid, .start = r.start }; char dir[600], g[600], b[16]; double t = ms(); int n, all = 1; static int failed; if (nh == MAXH || r.pid == failed) return;
	snprintf(h.from, sizeof h.from, "%s", from); snprintf(h.scope, sizeof h.scope, "yield-%d-%llu.scope", r.pid, r.start); snprintf(dir, sizeof dir, "%s" BACK "%s", base, h.scope);
	bool ok = start(h.scope, r.pid); for (int i = 0; ok && i < 200 && !(group(r.pid, g, sizeof g) && !strcmp(g, dir)); i++) nap(5);
	if (!ok || !group(r.pid, g, sizeof g) || strcmp(g, dir)) { say("could not move build %d, it runs on as before", r.pid); failed = r.pid; return; }
	for (int i = 0; i < 20; i++) { scan(); if (!(n = below(&r, from, pid, 4096))) break; all += n; for (int j = 0; j < n; j++) { snprintf(b, sizeof b, "%d", pid[j]); put(dir, "cgroup.procs", b); } }   /* its children, until none is left behind */
	n = slice(dir, LONG_NS); H[nh++] = h; say("build %d gives way: %d processes, %d threads, %.0f ms", r.pid, all, n, ms() - t);
}
static void back(struct held *h)
{
	char dir[600], p[700], l[32]; int n = 0; snprintf(dir, sizeof dir, "%s" BACK "%s", base, h->scope); slice(dir, 0); snprintf(p, sizeof p, "%s/cgroup.procs", dir);
	for (int r = 0, left = 1; r < 20 && left && !access(h->from, F_OK); r++) { FILE *f = fopen(p, "re"); if (!f) break; left = 0; while (fgets(l, sizeof l, f)) { left = 1; l[strcspn(l, "\n")] = 0; n += put(h->from, "cgroup.procs", l); } fclose(f); }
	if (n) say("build %d is done, %d processes put back", h->root, n);
	*h = H[--nh];
}
static void look(void)
{
	char g[600]; scan(); static int busy[MAXP]; memset(busy, 0, sizeof(int) * np);
	for (int i = 0; i < np; i++) if (P[i].listed) { struct proc *r = top(P + i); if (r) busy[r - P] += running(P + i); }
	static struct proc roots[MAXH]; int n = 0; for (int i = 0; i < np && n < MAXH; i++) if (busy[i] >= MINBUSY) roots[n++] = P[i];          /* take() scans again, so copy first */
	for (int i = 0; i < n; i++) if (group(roots[i].pid, g, sizeof g) && ours(roots + i, g)) take(roots[i], g);
}
static void check(void) /* every 2 s, only while a build is held */
{
	scan();
	for (int i = nh - 1; i >= 0; i--) {
		char p[700], l[32]; int n = 0, k = 0; snprintf(p, sizeof p, "%s" BACK "%s/cgroup.procs", base, H[i].scope); FILE *f = fopen(p, "re");
		if (f) { while (fgets(l, sizeof l, f)) { struct proc *q = find(atoi(l)); n++; if (q) k += running(q); } fclose(f); }
		if (!n) H[i] = H[--nh]; else if (k) H[i].quiet = 0; else if (++H[i].quiet >= QUIET) back(H + i);
	}
}
static void stop(int s) { (void)s; quit = 1; }
int main(int c, char **v)
{
	char b[600], *e; FILE *f = c > 1 ? fopen(v[1], "re") : 0; if (!f) { fprintf(stderr, "usage: eyelinux-yieldd PROGRAMS [--test PART [BYTES]]\n"); return 2; }
	while (fgets(b, sizeof b, f) && nn < MAXN) { b[strcspn(b, " \t\r\n#")] = 0; if (*b && strcmp(b, "*")) snprintf(names[nn++], sizeof *names, "%.15s", b); }
	fclose(f); if (c > 3 && !strcmp(v[2], "--test")) { only = v[3]; mem = v[4]; }
	char want[40]; snprintf(want, sizeof want, "/user@%d.service", getuid()); if (!nn || !group(getpid(), b, sizeof b) || !(e = strstr(b, want))) { fprintf(stderr, "no program names, or not inside the user's session\n"); return 1; }
	e[strlen(want)] = 0; snprintf(base, sizeof base, "%.255s", b);
	int psi = open("/proc/pressure/cpu", O_RDWR | O_NONBLOCK | O_CLOEXEC); if (psi < 0 || write(psi, "some 100000 2000000", 20) < 0) { perror("/proc/pressure/cpu"); return 1; }   /* 20 bytes: the kernel drops the last one */
	snprintf(b, sizeof b, "%s" BACK, base); DIR *d = opendir(b); struct dirent *x; while (d && (x = readdir(d))) if (!strncmp(x->d_name, "yield-", 6)) { char g[900]; snprintf(g, sizeof g, "%s%s", b, x->d_name); slice(g, 0); } if (d) closedir(d); /* left by a crash */
	struct sigaction a = { .sa_handler = stop }; sigaction(SIGTERM, &a, 0); sigaction(SIGINT, &a, 0); sigset_t block, open_; sigemptyset(&block); sigaddset(&block, SIGTERM); sigaddset(&block, SIGINT); sigprocmask(SIG_BLOCK, &block, &open_);
	double next = 0;
	while (!quit) {
		struct pollfd p = { psi, POLLPRI, 0 }; double w = next - ms(); struct timespec t = { w > 0 ? w / 1e3 : 0, w > 0 ? (long)(w * 1e6) % 1000000000 : 0 };
		int r = ppoll(&p, 1, nh ? &t : 0, &open_); if (r < 0 && errno != EINTR) return 1;
		if (r > 0 && p.revents & POLLERR) return 1;
		if (r > 0) look();
		if (nh && ms() >= next) { if (next) check(); next = ms() + TICK_MS; }
		if (!nh) next = 0;
	}
	while (nh) back(H + nh - 1);
	struct rusage u; getrusage(RUSAGE_SELF, &u); say("stopped: %ld looks, %.0f ms of processor time, %ld wake-ups", scans, u.ru_utime.tv_sec * 1e3 + u.ru_utime.tv_usec / 1e3 + u.ru_stime.tv_sec * 1e3 + u.ru_stime.tv_usec / 1e3, u.ru_nvcsw); return 0;
}
