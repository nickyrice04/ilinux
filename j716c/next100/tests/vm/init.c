/* Stands in for systemd in the rehearsal: reports what the trial start looks like, loads the drivers this Mac uses, then crashes the kernel on purpose. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>
static void show(const char *name, const char *path)
{
	char b[4096]; int f = open(path, O_RDONLY); ssize_t n = f < 0 ? -1 : read(f, b, sizeof b - 1);
	if (f >= 0) close(f);
	if (n < 0) { printf("T %s: missing (%s)\n", name, strerror(errno)); return; }
	b[n] = 0; b[strcspn(b, "\n")] = 0; printf("T %s: %s\n", name, b);
}
int main(void)
{
	struct utsname u; char line[512]; int ok = 0, bad = 0;
	setvbuf(stdout, 0, _IOLBF, 0); mount("proc", "/proc", "proc", 0, 0); mount("sys", "/sys", "sysfs", 0, 0); mount("dev", "/dev", "devtmpfs", 0, 0);
	int c = open("/dev/console", O_WRONLY); if (c >= 0) dup2(c, 1);
	uname(&u); printf("T release: %s\n", u.release); show("command line", "/proc/cmdline"); show("root", "/mark"); show("panic", "/proc/sys/kernel/panic");
	show("mem_sleep", "/sys/power/mem_sleep"); show("pm_test", "/sys/power/pm_test"); show("watchdog open_timeout", "/sys/module/watchdog/parameters/open_timeout");
	FILE *l = fopen("/m/order", "r");
	while (l && fgets(line, sizeof line, l)) {
		char *p = line, *args; p[strcspn(p, "\n")] = 0; args = strchr(p, ' '); if (args) *args++ = 0; else args = "";
		int f = open(p, O_RDONLY); long r = f < 0 ? -1 : syscall(SYS_finit_module, f, args, 0); int e = errno; if (f >= 0) close(f);
		if (!r || e == EEXIST) ok++; else { bad++; printf("T not loaded: %s: %s\n", strrchr(p, '/') + 1, strerror(e)); }
	}
	printf("T drivers loaded: %d, not loaded: %d\n", ok, bad); show("drm_aurora in use by", "/sys/module/drm_aurora/refcnt");
	show("taint", "/proc/sys/kernel/tainted"); printf("T crashing on purpose\n"); sleep(1); sync();
	int s = open("/proc/sys/kernel/sysrq", O_WRONLY); if (s >= 0) { if (write(s, "1", 1) < 0) perror("sysrq"); close(s); }
	s = open("/proc/sysrq-trigger", O_WRONLY); if (s < 0 || write(s, "c", 1) < 0) printf("T no crash possible\n");
	for (;;) pause();
}
