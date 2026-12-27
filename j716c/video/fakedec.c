/* REHEARSALS ONLY, never installed. Pretends to be the video decoder for one program, so that what Chromium, mpv and our own
 * parts do with it can be tried without the chip. It "decodes" every frame at once into a grey picture. Loaded below the real parts.
 *   FAKE_FAIL=N  from frame N of a stream on, every frame comes back marked as failed, as the real driver does after one bad frame
 *   FAKE_LOG=1   says what it is asked and does not know */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <pthread.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <sys/syscall.h>
#include <time.h>
#include <unistd.h>
#include <linux/media.h>
#include <linux/udmabuf.h>
#include <linux/videodev2.h>
#define OUT V4L2_BUF_TYPE_VIDEO_OUTPUT_MPLANE
#define CAP V4L2_BUF_TYPE_VIDEO_CAPTURE_MPLANE
#define SLOT (32u << 20)
#define N 64
enum { NONE, VIDEO, MEDIA, REQUEST };
struct buf { int queued, done, bad; struct timeval ts; struct v4l2_buffer b; unsigned int used; };
struct dev { int kind, on[2], n[2], depth, frame, waiting; __u32 mem[2]; struct v4l2_pix_format_mplane f[2]; struct buf b[2][N]; int order[2][N], len[2], ready[2][N], rlen[2]; int vfd, slot; };
static struct dev *T[4096];
static pthread_mutex_t M = PTHREAD_MUTEX_INITIALIZER;
static int mem = -1, udma = -1, fail_at = 1 << 30, talk;
static int (*r_open)(const char *, int, ...), (*r_ioctl)(int, unsigned long, ...), (*r_poll)(struct pollfd *, nfds_t, int);
static void say(const char *a, unsigned long b) { char s[160]; if (!talk) return; int n = snprintf(s, sizeof s, "fakedec: %s %lx\n", a, b); (void)!write(2, s, n); }
__attribute__((constructor)) static void start(void)
{
	if (r_ioctl) return;
	r_open = dlsym(RTLD_NEXT, "open"); r_poll = dlsym(RTLD_NEXT, "poll"); r_ioctl = dlsym(RTLD_NEXT, "ioctl");
	talk = getenv("FAKE_LOG") != NULL; if (getenv("FAKE_FAIL")) fail_at = atoi(getenv("FAKE_FAIL"));
	mem = memfd_create("fakedec", MFD_CLOEXEC | MFD_ALLOW_SEALING);
	if (mem < 0 || ftruncate(mem, (off_t)SLOT * 2 * N) || fcntl(mem, F_ADD_SEALS, F_SEAL_SHRINK)) say("no memory", errno);
	udma = r_open("/dev/udmabuf", O_RDWR | O_CLOEXEC); if (udma < 0) say("no udmabuf", errno);
}
/* The program may close a descriptor behind our back and the number comes back as something else: check what it is now. */
static struct dev *get(int fd, int kind)
{
	struct stat s;
	if (fd < 0 || fd >= 4096 || !T[fd]) return NULL;
	if (fstat(fd, &s) || !S_ISCHR(s.st_mode) || s.st_rdev != 0x103) { T[fd] = NULL; return NULL; }
	return !kind || T[fd]->kind == kind ? T[fd] : NULL;
}
static int add(int fd, int kind)
{
	if (fd < 0 || fd >= 4096) return fd;
	struct dev *d = calloc(1, sizeof *d); d->kind = kind; d->depth = 8; d->vfd = -1;
	for (int i = 0; i < 2; i++) { d->f[i].width = 64; d->f[i].height = 64; d->f[i].num_planes = 1; }
	d->f[0].pixelformat = V4L2_PIX_FMT_HEVC_SLICE; d->f[1].pixelformat = V4L2_PIX_FMT_NV12;
	pthread_mutex_lock(&M); T[fd] = d; pthread_mutex_unlock(&M); return fd;
}
static int fopen_(const char *p, int fl, mode_t m)
{
	int v = p && !strcmp(p, "/dev/video-dec0"), z = p && !strcmp(p, "/dev/zero") && (fl & O_ACCMODE) == O_RDWR, k = p && !strcmp(p, "/dev/media-dec0");
	if (!r_open) start();
	if (z) p = "/dev/null";                    /* the VA driver finds the node by its number; ours is that of /dev/zero */
	int fd = r_open(p, fl, m); return v || z ? add(fd, VIDEO) : k ? add(fd, MEDIA) : fd;
}
#define OPEN(n) int n(const char *p, int fl, ...) { mode_t m = 0; if (fl & (O_CREAT | O_TMPFILE)) { va_list a; va_start(a, fl); m = va_arg(a, mode_t); va_end(a); } return fopen_(p, fl, m); }
OPEN(open) OPEN(open64)
int __open_2(const char *p, int fl) { return fopen_(p, fl, 0); }
int __open64_2(const char *p, int fl) { return fopen_(p, fl, 0); }

static const __u32 coded[] = { V4L2_PIX_FMT_HEVC_SLICE, V4L2_PIX_FMT_H264_SLICE, V4L2_PIX_FMT_VP9_FRAME, V4L2_PIX_FMT_AV1_FRAME };
static int fail(int e) { errno = e; return -1; }
static void fit(struct dev *d, struct v4l2_format *f)
{
	struct v4l2_pix_format_mplane *p = &f->fmt.pix_mp; int o = f->type == OUT; struct v4l2_plane_pix_format *q = &p->plane_fmt[0];
	if (p->width < 64) p->width = o ? 64 : d->f[0].width; if (p->height < 64) p->height = o ? 64 : d->f[0].height;
	p->width = (p->width + 63) & ~63u; p->height = (p->height + 15) & ~15u; p->num_planes = 1; p->field = V4L2_FIELD_NONE;
	if (o) { if (q->sizeimage < 1u << 20) q->sizeimage = 1u << 20; if (q->sizeimage > SLOT) q->sizeimage = SLOT; q->bytesperline = 0; return; }
	p->pixelformat = d->depth == 10 ? V4L2_PIX_FMT_P010 : V4L2_PIX_FMT_NV12;
	q->bytesperline = ((d->depth == 10 ? 2 : 1) * p->width + 255) & ~255u; q->sizeimage = q->bytesperline * p->height * 3 / 2;
}
static int controls(struct dev *d, struct v4l2_ext_controls *c, int set)
{
	for (unsigned int i = 0; i < c->count; i++) {
		struct v4l2_ext_control *x = &c->controls[i];
		if (!set) { if (x->id == V4L2_CID_STATELESS_HEVC_DECODE_MODE || x->id == V4L2_CID_STATELESS_H264_DECODE_MODE) x->value = 1; else if (x->id == V4L2_CID_STATELESS_H264_START_CODE || x->id == V4L2_CID_STATELESS_HEVC_START_CODE) x->value = 0; else { say("G_EXT_CTRLS of", x->id); return fail(EINVAL); } continue; }
		if (x->id == V4L2_CID_STATELESS_VP9_FRAME) d->depth = ((struct v4l2_ctrl_vp9_frame *)x->ptr)->bit_depth;
		if (x->id == V4L2_CID_STATELESS_AV1_SEQUENCE) d->depth = ((struct v4l2_ctrl_av1_sequence *)x->ptr)->bit_depth;
		if (x->id == V4L2_CID_STATELESS_H264_SPS) d->depth = ((struct v4l2_ctrl_h264_sps *)x->ptr)->bit_depth_luma_minus8 + 8;
		if (x->id == V4L2_CID_STATELESS_HEVC_SPS) d->depth = ((struct v4l2_ctrl_hevc_sps *)x->ptr)->bit_depth_luma_minus8 + 8;
	}
	return 0;
}
static int range(__u32 id, int *lo, int *hi)
{
	switch (id) {
	case V4L2_CID_MPEG_VIDEO_HEVC_PROFILE: *lo = 0; *hi = 2; return 0;
	case V4L2_CID_MPEG_VIDEO_H264_PROFILE: *lo = 1; *hi = V4L2_MPEG_VIDEO_H264_PROFILE_HIGH_10; return 0;
	case V4L2_CID_MPEG_VIDEO_VP9_PROFILE: *lo = 0; *hi = 2; return 0;
	case V4L2_CID_MPEG_VIDEO_AV1_PROFILE: *lo = 0; *hi = 0; return 0;
	case V4L2_CID_STATELESS_HEVC_DECODE_MODE: case V4L2_CID_STATELESS_H264_DECODE_MODE: *lo = *hi = 1; return 0;
	case V4L2_CID_STATELESS_HEVC_START_CODE: case V4L2_CID_STATELESS_H264_START_CODE: *lo = *hi = 0; return 0;
	}
	return id == V4L2_CID_STATELESS_AV1_FILM_GRAIN || id == V4L2_CID_STATELESS_HEVC_SLICE_PARAMS || id == V4L2_CID_STATELESS_HEVC_ENTRY_POINT_OFFSETS || id == V4L2_CID_STATELESS_HEVC_SCALING_MATRIX ? (*lo = *hi = 0) : -1;
}
static void drop(int *q, int *n) { memmove(q, q + 1, --*n * sizeof *q); }
static void work(struct dev *d)
{
	while (d->on[0] && d->on[1] && d->len[0] && d->len[1]) {
		int o = d->order[0][0], c = d->order[1][0], bad = d->frame++ >= fail_at; struct buf *x = &d->b[0][o], *y = &d->b[1][c];
		drop(d->order[0], &d->len[0]); drop(d->order[1], &d->len[1]);
		x->bad = y->bad = bad; y->b.timestamp = x->b.timestamp; y->b.flags |= V4L2_BUF_FLAG_TIMESTAMP_COPY;
		d->ready[0][d->rlen[0]++] = o; d->ready[1][d->rlen[1]++] = c; if (bad && d->frame == fail_at + 1) say("first failed frame", d->frame - 1);
	}
}
static void describe(struct dev *d, struct v4l2_buffer *b)
{
	int o = b->type == OUT ? 0 : 1;
	b->length = 1; b->memory = d->mem[o]; if (!b->m.planes) return;
	b->m.planes[0].length = d->f[o].plane_fmt[0].sizeimage; b->m.planes[0].data_offset = 0;
	if (d->mem[o] == V4L2_MEMORY_MMAP) b->m.planes[0].m.mem_offset = (o * N + b->index) * SLOT;
}
static int video(struct dev *d, unsigned int req, void *arg)
{
	switch (req) {
	case VIDIOC_QUERYCAP: { struct v4l2_capability *c = arg; memset(c, 0, sizeof *c); strcpy((char *)c->driver, "avd"); strcpy((char *)c->card, "avd"); strcpy((char *)c->bus_info, "platform:2309080000.avd"); c->device_caps = V4L2_CAP_VIDEO_M2M_MPLANE | V4L2_CAP_STREAMING; c->capabilities = c->device_caps | V4L2_CAP_DEVICE_CAPS; return 0; }
	case VIDIOC_ENUM_FMT: { struct v4l2_fmtdesc *f = arg; if (f->type == OUT) { if (f->index > 3) return fail(EINVAL); f->pixelformat = coded[f->index]; f->flags = V4L2_FMT_FLAG_COMPRESSED; return 0; }
		if (f->type != CAP || f->index) return fail(EINVAL); f->flags = 0; f->pixelformat = d->depth == 10 ? V4L2_PIX_FMT_P010 : V4L2_PIX_FMT_NV12; return 0; }
	case VIDIOC_ENUM_FRAMESIZES: { struct v4l2_frmsizeenum *f = arg; if (f->index) return fail(EINVAL); f->type = V4L2_FRMSIZE_TYPE_CONTINUOUS; f->stepwise = (struct v4l2_frmsize_stepwise){ 1, 4096, 1, 1, 4096, 1 }; return 0; }
	case VIDIOC_QUERYCTRL: { struct v4l2_queryctrl *q = arg; int a, b; if (range(q->id, &a, &b)) return fail(EINVAL); q->type = V4L2_CTRL_TYPE_MENU; q->minimum = a; q->maximum = b; q->step = 1; q->default_value = a; q->flags = 0; return 0; }
	case VIDIOC_QUERY_EXT_CTRL: { struct v4l2_query_ext_ctrl *q = arg; int a, b; if (range(q->id, &a, &b)) return fail(EINVAL); q->type = V4L2_CTRL_TYPE_MENU; q->minimum = a; q->maximum = b; q->step = 1; q->default_value = a; q->flags = 0; q->elems = 1; q->elem_size = 4; q->nr_of_dims = 0; if (q->id == V4L2_CID_STATELESS_HEVC_SLICE_PARAMS || q->id == V4L2_CID_STATELESS_HEVC_ENTRY_POINT_OFFSETS) { q->nr_of_dims = 1; q->dims[0] = 600; q->elems = 600; q->flags = V4L2_CTRL_FLAG_DYNAMIC_ARRAY; } return 0; }
	case VIDIOC_QUERYMENU: { struct v4l2_querymenu *q = arg; int a, b; if (range(q->id, &a, &b) || (int)q->index < a || (int)q->index > b || (q->id == V4L2_CID_MPEG_VIDEO_VP9_PROFILE && q->index == 1)) return fail(EINVAL); strcpy((char *)q->name, "x"); return 0; }
	case VIDIOC_G_EXT_CTRLS: return controls(d, arg, 0);
	case VIDIOC_S_EXT_CTRLS: case VIDIOC_TRY_EXT_CTRLS: return controls(d, arg, 1);
	case VIDIOC_TRY_FMT: case VIDIOC_S_FMT: { struct v4l2_format *f = arg; if (f->type != OUT && f->type != CAP) return fail(EINVAL); int o = f->type == OUT ? 0 : 1; fit(d, f); if (req == VIDIOC_S_FMT) { d->f[o] = f->fmt.pix_mp; if (!o) { struct v4l2_format c = { .type = CAP }; fit(d, &c); d->f[1] = c.fmt.pix_mp; } } return 0; }
	case VIDIOC_G_FMT: { struct v4l2_format *f = arg; if (f->type != OUT && f->type != CAP) return fail(EINVAL); f->fmt.pix_mp = d->f[f->type == OUT ? 0 : 1]; if (f->type == CAP) { fit(d, f); d->f[1] = f->fmt.pix_mp; } return 0; }
	case VIDIOC_REQBUFS: { struct v4l2_requestbuffers *r = arg; int o = r->type == OUT ? 0 : 1; if (r->count > N) r->count = N; d->n[o] = r->count; d->mem[o] = r->memory; d->len[o] = d->rlen[o] = 0; r->capabilities = V4L2_BUF_CAP_SUPPORTS_REQUESTS | V4L2_BUF_CAP_SUPPORTS_MMAP | V4L2_BUF_CAP_SUPPORTS_DMABUF; return 0; }
	case VIDIOC_CREATE_BUFS: { struct v4l2_create_buffers *r = arg; int o = r->format.type == OUT ? 0 : 1; r->capabilities = V4L2_BUF_CAP_SUPPORTS_REQUESTS | V4L2_BUF_CAP_SUPPORTS_MMAP | V4L2_BUF_CAP_SUPPORTS_DMABUF | (o ? 0 : V4L2_BUF_CAP_SUPPORTS_M2M_HOLD_CAPTURE_BUF); r->index = d->n[o]; if (!r->count) return 0; if (d->n[o] + r->count > N) return fail(ENOMEM); d->n[o] += r->count; d->mem[o] = r->memory; if (r->format.fmt.pix_mp.plane_fmt[0].sizeimage > d->f[o].plane_fmt[0].sizeimage) d->f[o].plane_fmt[0].sizeimage = r->format.fmt.pix_mp.plane_fmt[0].sizeimage; return 0; }
	case VIDIOC_QUERYBUF: { struct v4l2_buffer *b = arg; int o = b->type == OUT ? 0 : 1; if ((int)b->index >= d->n[o]) return fail(EINVAL); describe(d, b); return 0; }
	case VIDIOC_EXPBUF: { struct v4l2_exportbuffer *e = arg; int o = e->type == OUT ? 0 : 1; if ((int)e->index >= d->n[o] || udma < 0) return fail(EINVAL); unsigned int size = (d->f[o].plane_fmt[0].sizeimage + 16383) & ~16383u; off_t at = (off_t)(o * N + e->index) * SLOT;
		if (o) { void *p = mmap64(NULL, size, PROT_READ | PROT_WRITE, MAP_SHARED, mem, at); if (p != MAP_FAILED) { memset(p, 128, size); munmap(p, size); } }
		struct udmabuf_create u = { .memfd = mem, .flags = UDMABUF_FLAGS_CLOEXEC, .offset = at, .size = size }; e->fd = r_ioctl(udma, UDMABUF_CREATE, &u); if (e->fd < 0) { say("udmabuf refused", errno); return -1; } return 0; }
	case VIDIOC_STREAMON: case VIDIOC_STREAMOFF: { int o = *(int *)arg == OUT ? 0 : 1; d->on[o] = req == VIDIOC_STREAMON; if (!d->on[o]) { d->len[o] = d->rlen[o] = 0; d->frame = 0; } else work(d); return 0; }
	case VIDIOC_QBUF: { struct v4l2_buffer *b = arg; int o = b->type == OUT ? 0 : 1; if (b->index >= N) return fail(EINVAL); d->b[o][b->index].b = *b;
		if (b->flags & V4L2_BUF_FLAG_REQUEST_FD) { struct dev *r = get(b->request_fd, REQUEST); if (!r) return fail(EINVAL); r->slot = b->index; for (int i = 0; i < 4096; i++) if (T[i] == d) r->vfd = i; r->waiting = 1; return 0; }
		d->order[o][d->len[o]++] = b->index; work(d); return 0; }
	case VIDIOC_DQBUF: { struct v4l2_buffer *b = arg; int o = b->type == OUT ? 0 : 1; if (!d->rlen[o]) return fail(EAGAIN); int i = d->ready[o][0]; drop(d->ready[o], &d->rlen[o]); struct v4l2_plane *p = b->m.planes; *b = d->b[o][i].b; b->m.planes = p; b->index = i; describe(d, b); b->flags = V4L2_BUF_FLAG_TIMESTAMP_COPY | (d->b[o][i].bad ? V4L2_BUF_FLAG_ERROR : 0); if (p) p[0].bytesused = o ? d->f[1].plane_fmt[0].sizeimage : 0; return 0; }
	}
	say("asked for unknown", req); return fail(ENOTTY);
}
int ioctl(int fd, unsigned long rq, ...)
{
	va_list a; va_start(a, rq); void *arg = va_arg(a, void *); va_end(a); unsigned int req = rq; int ret;
	if (!r_ioctl) start();
	struct dev *d = get(fd, 0); if (!d) return r_ioctl(fd, rq, arg);
	pthread_mutex_lock(&M);
	if (d->kind == VIDEO) ret = video(d, req, arg);
	else if (req == MEDIA_IOC_DEVICE_INFO) { struct media_device_info *m = arg; memset(m, 0, sizeof *m); strcpy(m->driver, "avd"); strcpy(m->model, "avd"); strcpy(m->bus_info, "platform:2309080000.avd"); ret = 0; }
	else if (req == MEDIA_IOC_G_TOPOLOGY) { struct media_v2_topology *t = arg; if (t->ptr_interfaces && t->num_interfaces) { struct media_v2_interface *i = (void *)(uintptr_t)t->ptr_interfaces; memset(i, 0, sizeof *i); i->intf_type = MEDIA_INTF_T_V4L_VIDEO; i->devnode.major = 1; i->devnode.minor = 5; } t->num_interfaces = 1; ret = 0; }
	else if (req == MEDIA_IOC_REQUEST_ALLOC) { int n = fcntl(fd, F_DUPFD_CLOEXEC, 3); pthread_mutex_unlock(&M); add(n, REQUEST); pthread_mutex_lock(&M); *(int *)arg = n; ret = n < 0 ? -1 : 0; }
	else if (req == MEDIA_REQUEST_IOC_QUEUE) { struct dev *v = get(d->vfd, VIDEO); if (!v || !d->waiting) ret = fail(ENOENT); else { v->order[0][v->len[0]++] = d->slot; d->waiting = 0; work(v); ret = 0; } }
	else if (req == MEDIA_REQUEST_IOC_REINIT) ret = 0;
	else { say("media asked for unknown", req); ret = fail(ENOTTY); }
	pthread_mutex_unlock(&M); return ret;
}
int poll(struct pollfd *p, nfds_t n, int ms)
{
	struct pollfd q[32]; int mine = 0; struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); long long end = t.tv_sec * 1000ll + t.tv_nsec / 1000000 + ms;
	if (!r_poll) start();
	for (nfds_t i = 0; i < n && n <= 32; i++) mine |= !!get(p[i].fd, 0);
	if (!mine) return r_poll(p, n, ms);
	for (;;) {
		int got = 0;
		for (nfds_t i = 0; i < n; i++) { q[i] = p[i]; if (get(p[i].fd, 0)) q[i].fd = -1; }
		r_poll(q, n, 0); pthread_mutex_lock(&M);
		for (nfds_t i = 0; i < n; i++) {
			struct dev *d = get(p[i].fd, 0); short r = q[i].revents;
			if (d && d->kind == REQUEST) r = POLLPRI & p[i].events; else if (d && d->kind == VIDEO) r = ((d->rlen[1] ? POLLIN : 0) | (d->rlen[0] ? POLLOUT : 0)) & p[i].events; else if (d) r = 0;
			p[i].revents = r; got += !!r;
		}
		pthread_mutex_unlock(&M); clock_gettime(CLOCK_MONOTONIC, &t);
		if (got || (ms >= 0 && t.tv_sec * 1000ll + t.tv_nsec / 1000000 >= end)) return got;
		nanosleep(&(struct timespec){ 0, 1000000 }, NULL);
	}
}
int __poll_chk(struct pollfd *p, nfds_t n, int ms, size_t s) { (void)s; return poll(p, n, ms); }
static void *map(void *a, size_t l, int pr, int fl, int fd, off_t o)
{
	if (fd >= 0 && !(fl & MAP_ANONYMOUS) && T[fd < 4096 ? fd : 0] && get(fd, VIDEO)) fd = mem;
	return (void *)syscall(SYS_mmap, a, l, pr, fl, fd, o);
}
void *mmap(void *a, size_t l, int pr, int fl, int fd, off_t o) { return map(a, l, pr, fl, fd, o); }
void *mmap64(void *a, size_t l, int pr, int fl, int fd, off_t o) { return map(a, l, pr, fl, fd, o); }
