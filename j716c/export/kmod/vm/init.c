/* Guest init: load the encoder driver as the real system would, then encode through it and watch the
 * fabric vote. No firmware runs here, so every encode must fail cleanly and give the vote back. */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define STATUS "/sys/kernel/debug/apple-pmc/90100000.power-management/status"
#define KNOB "/sys/module/apple_ave/parameters/soc_floor"

static int load(const char *path)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC), rc;

	if (fd < 0)
		return -errno;
	rc = syscall(SYS_finit_module, fd, "", 0) ? -errno : 0;
	close(fd);
	return rc;
}

static int text(const char *path, char *b, int n)
{
	int fd = open(path, O_RDONLY), r = fd < 0 ? -1 : read(fd, b, n - 1);

	if (fd >= 0)
		close(fd);
	b[r > 0 ? r : 0] = 0;
	return r;
}

static void list(const char *dir)
{
	DIR *d = opendir(dir);
	struct dirent *e;

	printf("T ls %s:", dir);
	while (d && (e = readdir(d)))
		if (e->d_name[0] != '.')
			printf(" %s", e->d_name);
	printf("\n");
	if (d)
		closedir(d);
}

static long agent3(void)
{
	static char b[4096];
	char *p;

	if (text(STATUS, b, sizeof(b)) <= 0 || !(p = strstr(b, "agent3 floor: ")))
		return -1;
	return strtol(p + 14, NULL, 16);
}

static double now(void)
{
	struct timespec t;

	clock_gettime(CLOCK_MONOTONIC, &t);
	return t.tv_sec + t.tv_nsec / 1e9;
}

/* Run the encoder test program; print every change of the AP's vote until it is quiet again. */
static void encode(const char *tag, const char *dev)
{
	double t0 = now(), done = 0;
	long last = -2;
	int st = 0;
	pid_t p = fork();

	if (!p) {
		execl("/avebench", "avebench", "-d", dev, "-s", "640x480", "-i", "/frames",
		      "-n", "4", "-q", "2", NULL);
		_exit(127);
	}
	for (;;) {
		long v = agent3();

		if (v != last)
			printf("T %s t=%.1f vote=%#lx%s\n", tag, now() - t0, v, done ? " (program gone)" : "");
		last = v;
		if (!done && waitpid(p, &st, WNOHANG) == p) {
			done = now();
			printf("T %s t=%.1f program exit=%d\n", tag, done - t0,
			       WIFEXITED(st) ? WEXITSTATUS(st) : -WTERMSIG(st));
		}
		if (done && now() - done > 5)
			break;
		if (now() - t0 > 60) {
			printf("T %s timeout\n", tag);
			kill(p, 9);
			break;
		}
		usleep(20000);
	}
	printf("T %s final vote=%#lx\n", tag, agent3());
}

static void knob(const char *v)
{
	int fd = open(KNOB, O_WRONLY), r = fd < 0 ? -1 : write(fd, v, 1);

	printf("T knob %s write=%d\n", v, r);
	if (fd >= 0)
		close(fd);
}

int main(void)
{
	char line[256], b[256];
	FILE *f;
	int rc = 0, fd;

	setvbuf(stdout, NULL, _IOLBF, 0);
	mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
	mount("proc", "/proc", "proc", 0, "");
	mount("sysfs", "/sys", "sysfs", 0, "");
	mount("devtmpfs", "/dev", "devtmpfs", 0, "");
	mount("debugfs", "/sys/kernel/debug", "debugfs", 0, "");
	int c = open("/dev/console", O_RDWR);
	if (c >= 0) { dup2(c, 0); dup2(c, 1); dup2(c, 2); }
	fd = open("/frames", O_CREAT | O_WRONLY, 0600);
	printf("\nT start frames=%d\n", ftruncate(fd, 16 * 640 * 480 * 3 / 2));
	close(fd);
	f = fopen("/m/order", "r");
	while (f && fgets(line, sizeof(line), f)) {
		line[strcspn(line, "\n")] = 0;
		rc = load(line);
		printf("T load %s rc=%d\n", line, rc);
	}
	for (int i = 0; i < 100 && access("/dev/video10", F_OK); i++)
		usleep(50000);
	printf("T video10=%d vote=%#lx\n", access("/dev/video10", F_OK), agent3());
	list("/sys/bus/platform/drivers/apple-ave");
	list("/sys/bus/platform/drivers/apple-dart");
	list("/sys/bus/platform/drivers/apple-pmc");
	list("/sys/class/video4linux");
	text("/sys/kernel/debug/devices_deferred", b, sizeof(b));
	printf("T deferred=%s\n", b);
	text(KNOB, b, sizeof(b));
	printf("T knob=%s", *b ? b : "none\n");
	encode("first", "/dev/video10");
	encode("second", "/dev/video10");
	if (!access(KNOB, F_OK)) {
		knob("0");
		encode("off", "/dev/video10");
		knob("1");
	}
	rc = syscall(SYS_delete_module, "apple_ave", O_NONBLOCK) ? -errno : 0;
	printf("T unload rc=%d vote=%#lx\n", rc, agent3());
	text("/proc/sys/kernel/tainted", b, sizeof(b));
	printf("T taint=%s", b);
	printf("T end\n");
	sync();
	usleep(300000);
	reboot(LINUX_REBOOT_CMD_POWER_OFF);
	return 0;
}
