// SPDX-License-Identifier: GPL-2.0-only
/*
 * /init for the summit/sleep QEMU bench: mounts the pseudo file systems and
 * then serves one command per line on the console, so bench/qbench.py can
 * drive each boot step by step (and tell boots apart after a reset).
 *
 * Every reply is framed: "@@ OK <id> ..." or "@@ ERR <id> <errno> ...";
 * file contents come between "@@ BEGIN <id>" and "@@ END <id>". Commands:
 *
 *   <id> insmod <file> [params...]     finit_module
 *   <id> rmmod <name>                  delete_module
 *   <id> w <path> <text...>            write text (no newline) to a file
 *   <id> r <path>                      print a text file
 *   <id> b64 <path>                    print a file base64-encoded
 *   <id> ls <dir>                      list a directory
 *   <id> sleep <ms>
 *   <id> sync
 *   <id> reboot | poweroff
 *
 * Built static; runs only inside the QEMU guest.
 */
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>

static void say(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
#include <stdarg.h>
static void say(const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vprintf(fmt, ap);
	va_end(ap);
	fflush(stdout);
}

static void mnt(const char *src, const char *dir, const char *type)
{
	mkdir(dir, 0755);
	if (mount(src, dir, type, 0, NULL) && errno != EBUSY)
		say("@@ NOTE mount %s on %s: %s\n", type, dir, strerror(errno));
}

static int cmd_insmod(char *file, char *params)
{
	int fd = open(file, O_RDONLY | O_CLOEXEC), ret;

	if (fd < 0)
		return -errno;
	ret = syscall(SYS_finit_module, fd, params ? params : "", 0);
	ret = ret ? -errno : 0;
	close(fd);
	return ret;
}

static int cmd_write(const char *path, const char *text)
{
	int fd = open(path, O_WRONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return -errno;
	n = write(fd, text, strlen(text));
	n = n < 0 ? -errno : 0;
	close(fd);
	return n;
}

static int cmd_read(const char *id, const char *path, int b64)
{
	static const char tbl[] =
		"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
	unsigned char buf[57];
	int fd = open(path, O_RDONLY | O_CLOEXEC);
	ssize_t n;

	if (fd < 0)
		return -errno;
	say("@@ BEGIN %s\n", id);
	for (;;) {
		n = b64 ? read(fd, buf, sizeof(buf)) : read(fd, buf, sizeof(buf));
		if (n <= 0)
			break;
		if (!b64) {
			fwrite(buf, 1, n, stdout);
			continue;
		}
		/* fill a whole 57-byte line when the file allows it */
		while (n < (ssize_t)sizeof(buf)) {
			ssize_t m = read(fd, buf + n, sizeof(buf) - n);

			if (m <= 0)
				break;
			n += m;
		}
		for (ssize_t i = 0; i < n; i += 3) {
			unsigned v = buf[i] << 16;
			int rem = n - i;

			if (rem > 1)
				v |= buf[i + 1] << 8;
			if (rem > 2)
				v |= buf[i + 2];
			putchar(tbl[v >> 18 & 63]);
			putchar(tbl[v >> 12 & 63]);
			putchar(rem > 1 ? tbl[v >> 6 & 63] : '=');
			putchar(rem > 2 ? tbl[v & 63] : '=');
		}
		putchar('\n');
	}
	close(fd);
	say("\n@@ END %s\n", id);
	return n < 0 ? -errno : 0;
}

static int cmd_ls(const char *id, const char *path)
{
	DIR *d = opendir(path);
	struct dirent *e;

	if (!d)
		return -errno;
	say("@@ BEGIN %s\n", id);
	while ((e = readdir(d)))
		if (e->d_name[0] != '.')
			say("%s\n", e->d_name);
	closedir(d);
	say("@@ END %s\n", id);
	return 0;
}

int main(void)
{
	struct termios t;
	char line[4096];

	mnt("proc", "/proc", "proc");
	mnt("sysfs", "/sys", "sysfs");
	mnt("devtmpfs", "/dev", "devtmpfs");
	mnt("tracefs", "/sys/kernel/tracing", "tracefs");
	mnt("debugfs", "/sys/kernel/debug", "debugfs");
	mnt("pstore", "/sys/fs/pstore", "pstore");

	if (!tcgetattr(0, &t)) {
		t.c_lflag &= ~(ECHO | ECHONL);
		tcsetattr(0, TCSANOW, &t);
	}
	setvbuf(stdout, NULL, _IOFBF, 1 << 16);
	say("@@ READY\n");

	while (fgets(line, sizeof(line), stdin)) {
		char *save, *id, *cmd, *a, *rest;
		int ret = -EINVAL;

		line[strcspn(line, "\r\n")] = 0;
		id = strtok_r(line, " ", &save);
		cmd = id ? strtok_r(NULL, " ", &save) : NULL;
		if (!cmd)
			continue;
		a = strtok_r(NULL, " ", &save);
		rest = save && *save ? save : NULL;

		if (!strcmp(cmd, "insmod") && a)
			ret = cmd_insmod(a, rest);
		else if (!strcmp(cmd, "rmmod") && a)
			ret = syscall(SYS_delete_module, a, O_NONBLOCK) ? -errno : 0;
		else if (!strcmp(cmd, "w") && a)
			ret = cmd_write(a, rest ? rest : "");
		else if (!strcmp(cmd, "r") && a)
			ret = cmd_read(id, a, 0);
		else if (!strcmp(cmd, "b64") && a)
			ret = cmd_read(id, a, 1);
		else if (!strcmp(cmd, "ls") && a)
			ret = cmd_ls(id, a);
		else if (!strcmp(cmd, "sleep") && a) {
			struct timespec ts = { atoi(a) / 1000, (atoi(a) % 1000) * 1000000L };

			nanosleep(&ts, NULL);
			ret = 0;
		} else if (!strcmp(cmd, "sync")) {
			sync();
			ret = 0;
		} else if (!strcmp(cmd, "reboot")) {
			say("@@ OK %s\n", id);
			reboot(RB_AUTOBOOT);
		} else if (!strcmp(cmd, "poweroff")) {
			say("@@ OK %s\n", id);
			reboot(RB_POWER_OFF);
		}
		if (ret)
			say("@@ ERR %s %d %s\n", id, -ret, strerror(-ret));
		else
			say("@@ OK %s\n", id);
	}
	say("@@ EOF\n");
	for (;;)
		pause();
}
