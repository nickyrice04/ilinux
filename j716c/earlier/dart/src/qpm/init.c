// SPDX-License-Identifier: GPL-2.0-only
/* Guest PID 1. Refuse to operate anywhere else. */
#include <fcntl.h>
#include <stdio.h>
#include <sys/reboot.h>
#include <sys/syscall.h>
#include <sys/utsname.h>
#include <unistd.h>
#include <string.h>

int main(void)
{
	struct utsname u;
	int fd;
	long r;
	if (getpid() != 1 || uname(&u) || strcmp(u.release, "7.3.0"))
		return 1;
	fd = open("/avd_link_test.ko", O_RDONLY | O_CLOEXEC);
	r = fd < 0 ? -1 : syscall(SYS_finit_module, fd, "", 0);
	if (r < 0)
		perror("Guest module");
	if (fd >= 0)
		close(fd);
	printf("@@ J716C_LINK %s\n", r ? "FAILED" : "PASSED");
	fflush(stdout);
	reboot(RB_POWER_OFF);
	return 1;
}
