/* Loaded only into Chromium's own helper starter (see chromium-zygote), from which the sandboxed "Video Decoder"
 * process is forked. It does a few small things, each only when that exact situation comes up:
 *  1. Chromium 153 looks for /dev/videoN and /dev/mediaN, but its decoder sandbox allows only /dev/video-decN and
 *     /dev/media-decN. If the sandbox refuses the first name, try the second. The sandbox still decides, and those
 *     names lead to the video decoder and nothing else (udev rule). It can only narrow what is opened.
 *  2. Chromium asks for "references + 2" picture buffers, too few at 60 fps. Ask for 4 more.
 *  3. Streams this pair gets wrong are refused before the first frame, so Chromium plays them in software:
 *     AV1 with film grain (the decoder does not add it) and anything over 8 bits (Chromium cannot lay out the P010
 *     pictures of this driver and would wait for ever without an error).
 *  4. HEVC is left out of the list of formats. Chromium does not send the slice details this driver needs, so
 *     pictures come out wrong and the decoder times out.
 *  5. Chromium ignores the mark on a picture that failed to decode and would go on showing wrong ones. Report an error
 *     instead: at the start of a video it then changes to software, later the video stops with an error.
 * And if there is no decoder on this machine (driver not started), the sandboxed decoder process quits at once. Chromium
 * then plays in software straight away instead of asking again for five seconds before the first video. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <stdarg.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <linux/videodev2.h>

static int (*real_open)(const char *, int, ...), (*real_open64)(const char *, int, ...), (*real_ioctl)(int, unsigned long, ...);
static int log_on;
__attribute__((constructor)) static void start(void)
{
	real_open = dlsym(RTLD_NEXT, "open"); real_open64 = dlsym(RTLD_NEXT, "open64"); real_ioctl = dlsym(RTLD_NEXT, "ioctl");
	log_on = getenv("CHROMIUM_VIDEO_LOG") != NULL;
	unsetenv("LD_PRELOAD");   /* never handed on to another program */
}
static void say(const char *m) { if (log_on) (void)!write(2, m, strlen(m)); }

/* "/dev/video7" -> "/dev/video-dec7", "/dev/media1" -> "/dev/media-dec1"; only 0 to 4, the names the sandbox knows. */
static int other_name(const char *p, char out[24])
{
	if (!p || strncmp(p, "/dev/", 5) || (strncmp(p + 5, "video", 5) && strncmp(p + 5, "media", 5))) return 0;
	if (p[10] < '0' || p[10] > '4' || p[11]) return 0;
	memcpy(out, p, 10); memcpy(out + 10, "-dec", 4); out[14] = p[10]; out[15] = 0;
	return 1;
}
static int opened(int fd, const char *p, int flags, int (*again)(const char *, int, ...))
{
	char q[24]; int e = errno;
	if (fd >= 0 || (e != EACCES && e != EPERM) || !other_name(p, q)) { errno = e; return fd; }
	fd = again(q, flags & ~(O_CREAT | O_TRUNC));
	if (fd >= 0) say("chromium-video: opened the decoder through its sandbox name\n");
	else if (errno == ENOENT && !strcmp(q, "/dev/video-dec0")) {
		/* Only a process inside Chromium's sandbox is refused /dev/null. Never quit anywhere else. */
		int n = again("/dev/null", O_RDONLY | O_CLOEXEC);
		if (n < 0 && errno == EACCES) { say("chromium-video: no decoder here, software from the start\n"); _exit(0); }
		if (n >= 0) close(n);
	}
	if (fd < 0) errno = e;
	return fd;
}
#define OPEN(name) \
int name(const char *p, int flags, ...) \
{ \
	mode_t m = 0; \
	if (flags & (O_CREAT | O_TMPFILE)) { va_list a; va_start(a, flags); m = va_arg(a, mode_t); va_end(a); } \
	if (!real_##name) start(); \
	return opened(real_##name(p, flags, m), p, flags, real_##name); \
}
OPEN(open)
OPEN(open64)
/* The checked form of open() that Chromium's compiler emits for calls without a file mode. */
int __open64_2(const char *p, int flags) { if (!real_open64) start(); return opened(real_open64(p, flags), p, flags, real_open64); }

/* Why a stream must not go to the decoder, or NULL. Chromium sends these before it asks for picture buffers. */
static const char *unfit(const struct v4l2_ext_controls *c)
{
	if (!c || !c->controls || c->count > 16) return NULL;
	for (unsigned int i = 0; i < c->count; i++) {
		const struct v4l2_ext_control *x = &c->controls[i]; unsigned int depth = 8;
		if (!x->ptr) continue;
		if (x->id == V4L2_CID_STATELESS_AV1_SEQUENCE && x->size >= sizeof(struct v4l2_ctrl_av1_sequence)) {
			const struct v4l2_ctrl_av1_sequence *s = x->ptr; depth = s->bit_depth;
			if (s->flags & V4L2_AV1_SEQUENCE_FLAG_FILM_GRAIN_PARAMS_PRESENT) return "chromium-video: film grain, left to software\n";
		} else if (x->id == V4L2_CID_STATELESS_VP9_FRAME && x->size >= sizeof(struct v4l2_ctrl_vp9_frame))
			depth = ((const struct v4l2_ctrl_vp9_frame *)x->ptr)->bit_depth;
		else if (x->id == V4L2_CID_STATELESS_H264_SPS && x->size >= sizeof(struct v4l2_ctrl_h264_sps))
			depth = 8 + ((const struct v4l2_ctrl_h264_sps *)x->ptr)->bit_depth_luma_minus8;
		if (depth > 8) return "chromium-video: more than 8 bits, left to software\n";
	}
	return NULL;
}
/* The list of formats without HEVC: the caller's numbering closes the gap. */
static int list_formats(int fd, unsigned long req, struct v4l2_fmtdesc *f)
{
	const struct v4l2_fmtdesc asked = *f;
	for (unsigned int i = 0, seen = 0; i < 64; i++) {
		*f = asked; f->index = i;
		int ret = real_ioctl(fd, req, f);
		if (ret) { int e = errno; *f = asked; errno = e; return ret; }
		if (f->pixelformat == V4L2_PIX_FMT_HEVC_SLICE) continue;
		if (seen++ == asked.index) { f->index = asked.index; return 0; }
	}
	*f = asked; errno = EINVAL; return -1;
}
int ioctl(int fd, unsigned long req, ...)
{
	va_list a; va_start(a, req); void *arg = va_arg(a, void *); va_end(a);
	if (!real_ioctl) start();
	switch (arg ? (unsigned int)req : 0) {
	case VIDIOC_S_EXT_CTRLS: {
		const char *why = unfit(arg);
		if (why) { say(why); errno = EINVAL; return -1; }
		break;
	}
	case VIDIOC_ENUM_FMT:
		if (((struct v4l2_fmtdesc *)arg)->type == V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE) return list_formats(fd, req, arg);
		break;
	case VIDIOC_DQBUF: {
		struct v4l2_buffer *b = arg; int ret = real_ioctl(fd, req, arg);
		if (!ret && b->type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE && (b->flags & V4L2_BUF_FLAG_ERROR)) { say("chromium-video: a frame failed, reported as an error\n"); errno = EIO; return -1; }
		return ret;
	}
	case VIDIOC_REQBUFS: {
		struct v4l2_requestbuffers *r = arg;
		if (r->type == V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE && r->memory == V4L2_MEMORY_MMAP && r->count > 2 && r->count < 28) {
			unsigned int asked = r->count; r->count += 4;
			int ret = real_ioctl(fd, req, arg);
			if (ret && errno == ENOMEM) { r->count = asked; return real_ioctl(fd, req, arg); }
			if (!ret) say("chromium-video: four more picture buffers\n");
			return ret;
		}
		break;
	}
	}
	return real_ioctl(fd, req, arg);
}
