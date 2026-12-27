/* Chromium 153 asks a stateless V4L2 decoder for "references + 2" picture buffers, one too few for each picture the
 * page is still showing. This raises that one request. It touches nothing else and does nothing in other processes. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdarg.h>
#include <stdlib.h>
#include <unistd.h>
#include <linux/videodev2.h>

typedef int (*ioctl_fn)(int, unsigned long, ...);
static ioctl_fn real;
__attribute__((constructor)) static void find(void) { real = (ioctl_fn)dlsym(RTLD_NEXT, "ioctl"); }

int ioctl(int fd, unsigned long req, ...)
{
	va_list ap; va_start(ap, req); void *arg = va_arg(ap, void *); va_end(ap);
	if (!real) { find(); if (!real) { errno = ENOSYS; return -1; } }
	if ((unsigned int)req == VIDIOC_REQBUFS && arg) {
		struct v4l2_requestbuffers *r = arg;
		if (r->type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE && r->memory == V4L2_MEMORY_MMAP && r->count > 2 && r->count < 28) {
			unsigned int asked = r->count;
			r->count += 4;
			int ret = real(fd, req, arg), e = errno;
			if (getenv("BUFSHIM_LOG")) { static const char m[] = "bufshim: raised a picture buffer request\n"; (void)!write(2, m, sizeof m - 1); }
			if (ret && e == ENOMEM) { r->count = asked; return real(fd, req, arg); }
			errno = e; return ret;
		}
	}
	return real(fd, req, arg);
}
