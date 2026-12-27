/*
 * Rehearsal only: pretends to be /dev/video0 for camstat (LD_PRELOAD).
 * Follows the 58 driver's source: one size until the first stream, then five.
 * FAKECAM_STATE  file whose existence means "already used since start"
 * FAKECAM_FIXED  set: five sizes from the start, as with the fixed driver
 * FAKECAM_FAIL   "", "start" (EIO at start), "stall" (no frames after 30), "bad" (error frames)
 */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <linux/videodev2.h>

static const int sizes[][2] = {{1920,1080},{640,480},{1280,720},{1280,960},{1080,1080}};
static const int rates[] = { 30, 25, 24, 20, 15 };
static int cam = -1, w = 1920, h = 1080, fps = 30, prio = 1, plf = 1, on, qd[8], head, tail;
static uint32_t seq;
static uint8_t *mem;
static double next_ms;
/* The real driver keeps size, rate and controls between programs, so this does too. */
static void keep(int save)
{
	char n[4096]; snprintf(n, sizeof(n), "%s.settings", getenv("FAKECAM_STATE") ?: "/nonexistent");
	FILE *f = fopen(n, save ? "w" : "r"); if (!f) return;
	if (save) fprintf(f, "%d %d %d %d %d", w, h, fps, prio, plf);
	else if (fscanf(f, "%d %d %d %d %d", &w, &h, &fps, &prio, &plf) != 5) abort();
	fclose(f);
}
static const char *failmode(void) { return getenv("FAKECAM_FAIL") ?: ""; }
static int used(void) { return getenv("FAKECAM_FIXED") || access(getenv("FAKECAM_STATE") ?: "/nonexistent", F_OK) == 0; }
static double ms(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec*1e3+t.tv_nsec/1e6; }
static double period(void) { return prio ? 1000.0 / 24 : 1000.0 / fps; } /* pretends the room is dim */

int open(const char *path, int flags, ...)
{
	static int (*real)(const char *, int, ...);
	va_list ap; va_start(ap, flags); int mode = va_arg(ap, int); va_end(ap);
	if (!real) real = dlsym(RTLD_NEXT, "open");
	if (!strcmp(path, "/dev/fakecam")) { cam = real("/dev/null", O_RDWR); keep(0); return cam; }
	return real(path, flags, mode);
}
static void setfmt(struct v4l2_format *f, int commit)
{
	int n = used() ? 5 : 1, best = 0; long bd = 1L << 40;
	for (int i = 0; i < n; i++) {
		long d = labs((long)sizes[i][0] - f->fmt.pix.width) + labs((long)sizes[i][1] - f->fmt.pix.height);
		if (d < bd) { bd = d; best = i; }
	}
	if (commit) { w = sizes[best][0]; h = sizes[best][1]; }
	f->fmt.pix.width = sizes[best][0]; f->fmt.pix.height = sizes[best][1];
	f->fmt.pix.bytesperline = (sizes[best][0] + 63) & ~63;
	f->fmt.pix.sizeimage = f->fmt.pix.bytesperline * sizes[best][1] * 3 / 2;
	f->fmt.pix.pixelformat = V4L2_PIX_FMT_NV12;
}
static double gauss(void) { double u = drand48() + 1e-12; return sqrt(-2*log(u)) * cos(2*M_PI*drand48()); }
static void draw(uint8_t *p)
{
	static float *g; if (!g) { g = malloc(4 * 65536); for (int i = 0; i < 65536; i++) g[i] = gauss(); }
	int st = (w + 63) & ~63; double sigma = 2.0, t = ms();
	double beat = plf == 1 ? 4.0 : 0.2; /* 50 Hz setting under 60 Hz light shows bands */
	for (int r = 0; r < h; r++) {
		double band = beat * sin(2*M_PI*(120.0*(t + r*0.012)/1000.0));
		int k = rand() & 65535;
		for (int c = 0; c < w; c++) {
			double v = 90 + 60.0*c/w + band + sigma*g[(k + c) & 65535] + (((c/64)+(r/64))&1 && c > w*3/4 ? 40 : 0);
			p[r*st+c] = v < 0 ? 0 : v > 255 ? 255 : v;
		}
	}
	memset(p + (size_t)st*h, 126, (size_t)st*h/2);
}
int ioctl(int fd, unsigned long req, ...)
{
	static int (*real)(int, unsigned long, ...);
	va_list ap; va_start(ap, req); void *a = va_arg(ap, void *); va_end(ap);
	if (!real) real = dlsym(RTLD_NEXT, "ioctl");
	if (fd != cam || cam < 0) return real(fd, req, a);
	switch (req) {
	case VIDIOC_QUERYCAP: strcpy((char *)((struct v4l2_capability *)a)->driver, "apple-isp");
		strcpy((char *)((struct v4l2_capability *)a)->card, "MacBook Pro Camera"); return 0;
	case VIDIOC_ENUM_FMT: if (((struct v4l2_fmtdesc *)a)->index) goto inval;
		((struct v4l2_fmtdesc *)a)->pixelformat = V4L2_PIX_FMT_NV12; return 0;
	case VIDIOC_ENUM_FRAMESIZES: { struct v4l2_frmsizeenum *s = a; if (s->index >= (used() ? 5u : 1u)) goto inval;
		s->discrete.width = sizes[s->index][0]; s->discrete.height = sizes[s->index][1]; return 0; }
	case VIDIOC_ENUM_FRAMEINTERVALS: { struct v4l2_frmivalenum *v = a; if (v->index >= 5) goto inval;
		v->discrete.numerator = 1; v->discrete.denominator = rates[v->index]; return 0; }
	case VIDIOC_G_FMT: { struct v4l2_format *f = a; f->fmt.pix.width = w; f->fmt.pix.height = h; setfmt(f, 0); return 0; }
	case VIDIOC_TRY_FMT: setfmt(a, 0); return 0;
	case VIDIOC_S_FMT: setfmt(a, 1); keep(1); return 0;
	case VIDIOC_G_PARM: case VIDIOC_S_PARM: { struct v4l2_streamparm *p = a;
		if (req == VIDIOC_S_PARM && p->parm.capture.timeperframe.denominator) fps = p->parm.capture.timeperframe.denominator, keep(1);
		p->parm.capture.timeperframe.numerator = 1; p->parm.capture.timeperframe.denominator = fps; return 0; }
	case VIDIOC_QUERY_EXT_CTRL: { struct v4l2_query_ext_ctrl *q = a; uint32_t id = q->id & ~V4L2_CTRL_FLAG_NEXT_CTRL;
		uint32_t next = id < V4L2_CID_POWER_LINE_FREQUENCY ? V4L2_CID_POWER_LINE_FREQUENCY :
				id < V4L2_CID_EXPOSURE_AUTO_PRIORITY ? V4L2_CID_EXPOSURE_AUTO_PRIORITY : 0;
		if (!next) goto inval;
		q->id = next; q->type = V4L2_CTRL_TYPE_INTEGER; q->flags = 0; q->minimum = 0;
		q->maximum = next == V4L2_CID_POWER_LINE_FREQUENCY ? 2 : 1; q->default_value = 1;
		strcpy(q->name, next == V4L2_CID_POWER_LINE_FREQUENCY ? "Power Line Frequency" : "Exposure, Dynamic Framerate"); return 0; }
	case VIDIOC_G_EXT_CTRLS: case VIDIOC_S_EXT_CTRLS: { struct v4l2_ext_control *c = ((struct v4l2_ext_controls *)a)->controls;
		int *v = c->id == V4L2_CID_POWER_LINE_FREQUENCY ? &plf : c->id == V4L2_CID_EXPOSURE_AUTO_PRIORITY ? &prio : NULL;
		if (c->id == V4L2_CID_GAIN) { c->value = prio ? 1024 : 1400; return 0; }
		if (c->id == V4L2_CID_EXPOSURE_ABSOLUTE) { c->value = prio ? 416 : 333; return 0; }
		if (!v) goto inval;
		if (req == VIDIOC_S_EXT_CTRLS) *v = c->value, keep(1); else c->value = *v;
		return 0; }
	case VIDIOC_REQBUFS: { struct v4l2_requestbuffers *r = a; if (r->count > 4) r->count = 4;
		if (r->count && !mem) mem = mmap(NULL, 4 * (4UL << 20), PROT_READ|PROT_WRITE, MAP_PRIVATE|MAP_ANONYMOUS, -1, 0);
		head = tail = 0; return 0; }
	case VIDIOC_QUERYBUF: { struct v4l2_buffer *b = a; b->length = ((w+63)&~63)*h*3/2; b->m.offset = b->index << 22; return 0; }
	case VIDIOC_QBUF: qd[tail++ & 7] = ((struct v4l2_buffer *)a)->index; return 0;
	case VIDIOC_STREAMON: { if (!strcmp(failmode(), "start")) { errno = EIO; return -1; }
		usleep(used() ? 150000 : 900000);
		FILE *f = fopen(getenv("FAKECAM_STATE") ?: "/dev/null", "w"); if (f) fclose(f);
		on = 1; seq = 0; next_ms = ms() + 200; return 0; }
	case VIDIOC_DQBUF: { struct v4l2_buffer *b = a; int i = qd[head++ & 7]; draw(mem + ((size_t)i << 22));
		double t = next_ms; next_ms = fmax(next_ms + period(), ms());
		b->index = i; b->sequence = seq++; b->flags = !strcmp(failmode(), "bad") && seq % 7 == 0 ? V4L2_BUF_FLAG_ERROR : 0;
		b->timestamp.tv_sec = t / 1e3; b->timestamp.tv_usec = (t - b->timestamp.tv_sec * 1e3) * 1e3; return 0; }
	case VIDIOC_STREAMOFF: on = 0; return 0;
	}
inval:
	errno = EINVAL; return -1;
}
int poll(struct pollfd *p, nfds_t n, int timeout)
{
	static int (*real)(struct pollfd *, nfds_t, int);
	if (!real) real = dlsym(RTLD_NEXT, "poll");
	if (n != 1 || p->fd != cam || !on) return real(p, n, timeout);
	if (!strcmp(failmode(), "stall") && seq > 30) { usleep(timeout * 1000); return 0; }
	double wait = next_ms - ms(); if (wait > 0) usleep(wait * 1000);
	p->revents = POLLIN; return 1;
}
void *mmap(void *addr, size_t len, int prot, int flags, int fd, off_t off)
{
	static void *(*real)(void *, size_t, int, int, int, off_t);
	if (!real) real = dlsym(RTLD_NEXT, "mmap");
	if (fd == cam && fd >= 0) return mem + off;
	return real(addr, len, prot, flags, fd, off);
}
int munmap(void *addr, size_t len)
{
	static int (*real)(void *, size_t);
	if (!real) real = dlsym(RTLD_NEXT, "munmap");
	if (mem && (uint8_t *)addr >= mem && (uint8_t *)addr < mem + (16UL << 20)) return 0;
	return real(addr, len);
}
