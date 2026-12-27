/* Guest init: load the camera driver as the real system would and ask it for
 * its sizes before any stream, the way an app does. Never streams. */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/reboot.h>
#include <linux/videodev2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <unistd.h>

static int load(const char *path)
{
	int fd = open(path, O_RDONLY | O_CLOEXEC), rc;

	if (fd < 0)
		return -errno;
	rc = syscall(SYS_finit_module, fd, "", 0) ? -errno : 0;
	close(fd);
	return rc;
}

static void show(const char *tag, const char *path)
{
	char b[256] = "";
	int fd = open(path, O_RDONLY), n = fd < 0 ? -1 : read(fd, b, sizeof(b) - 1);

	if (n > 0)
		b[strcspn(b, "\n")] = 0;
	printf("T %s=%s\n", tag, n > 0 ? b : "none");
	if (fd >= 0)
		close(fd);
}

static void ask(const char *when)
{
	struct v4l2_frmsizeenum s = { .pixel_format = V4L2_PIX_FMT_NV12 };
	int fd = -1, n = 0;

	for (int i = 0; i < 100 && fd < 0; i++) {
		fd = open("/dev/video0", O_RDWR | O_CLOEXEC);
		if (fd < 0)
			usleep(50000);
	}
	if (fd < 0) {
		printf("T %s video0=missing errno=%d\n", when, errno);
		return;
	}
	for (; !ioctl(fd, VIDIOC_ENUM_FRAMESIZES, &s); s.index++, n++) {
		struct v4l2_format f = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
		struct v4l2_frmivalenum v = { .pixel_format = V4L2_PIX_FMT_NV12,
			.width = s.discrete.width, .height = s.discrete.height };
		int set, iv;

		f.fmt.pix.pixelformat = V4L2_PIX_FMT_NV12;
		f.fmt.pix.width = s.discrete.width;
		f.fmt.pix.height = s.discrete.height;
		set = ioctl(fd, VIDIOC_S_FMT, &f) ? -errno : 0;
		iv = ioctl(fd, VIDIOC_ENUM_FRAMEINTERVALS, &v) ? -errno : 0;
		printf("T %s size=%ux%u set=%d got=%ux%u bytes=%u interval=%d %u/%u\n",
		       when, s.discrete.width, s.discrete.height, set,
		       f.fmt.pix.width, f.fmt.pix.height, f.fmt.pix.sizeimage, iv,
		       v.discrete.numerator, v.discrete.denominator);
	}
	printf("T %s sizes=%d\n", when, n);
	close(fd);
}

int main(void)
{
	char line[256];
	FILE *f;
	int rc = 0;

	setvbuf(stdout, NULL, _IOLBF, 0);
	mkdir("/proc", 0755); mkdir("/sys", 0755); mkdir("/dev", 0755);
	mount("proc", "/proc", "proc", 0, "");
	mount("sysfs", "/sys", "sysfs", 0, "");
	mount("devtmpfs", "/dev", "devtmpfs", 0, "");
	int c = open("/dev/console", O_RDWR);
	if (c >= 0) { dup2(c, 0); dup2(c, 1); dup2(c, 2); }
	printf("\nT start\n");
	show("release", "/proc/sys/kernel/osrelease");
	f = fopen("/m/order", "r");
	while (f && fgets(line, sizeof(line), f)) {
		line[strcspn(line, "\n")] = 0;
		show("taint-before-last", "/proc/sys/kernel/tainted");
		rc = load(line);
		printf("T load %s rc=%d\n", line, rc);
	}
	show("taint", "/proc/sys/kernel/tainted");
	show("modtaint", "/sys/module/apple_isp/taint");
	show("refcnt", "/sys/module/apple_isp/refcnt");
	ask("first");
	ask("again");
	rc = syscall(SYS_delete_module, "apple_isp", O_NONBLOCK) ? -errno : 0;
	printf("T unload rc=%d node=%d\n", rc, access("/dev/video0", F_OK));
	rc = load(line);
	printf("T reload rc=%d\n", rc);
	ask("reloaded");
	show("taint-end", "/proc/sys/kernel/tainted");
	printf("T end\n");
	sync();
	usleep(300000);
	reboot(LINUX_REBOOT_CMD_POWER_OFF);
	return 0;
}
