/*
 * camstat: camera facts and statistics, no pictures.
 *
 *   camstat info DEV
 *   camstat set DEV WIDTH HEIGHT FPS [CONTROL_ID=VALUE ...]
 *   camstat stream DEV WIDTH HEIGHT FPS SECONDS STATS_EVERY [STATS_FROM_SECOND]
 *
 * "info" only asks the driver questions. It never starts the camera.
 * "set" stores a size, a rate and controls for the next start. It never starts the camera.
 * "stream" captures NV12, computes numbers from the frames in memory and prints
 * JSON. It has no code that writes image data anywhere.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <math.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>
#include <linux/videodev2.h>

#define MAX_FRAMES 2000
#define NBUF 4

static double now_ms(clockid_t c)
{
	struct timespec t;

	clock_gettime(c, &t);
	return t.tv_sec * 1e3 + t.tv_nsec / 1e6;
}

static int xioctl(int fd, unsigned long req, void *arg)
{
	int r;

	do
		r = ioctl(fd, req, arg);
	while (r < 0 && errno == EINTR);
	return r;
}

static int fail(const char *what)
{
	printf("{\"ok\": false, \"step\": \"%s\", \"errno\": %d, \"error\": \"%s\"}\n",
	       what, errno, strerror(errno));
	fflush(stdout);
	return 1;
}

static int ctrl_get(int fd, uint32_t id, int *val)
{
	struct v4l2_ext_control c = { .id = id };
	struct v4l2_ext_controls cs = { .which = V4L2_CTRL_WHICH_CUR_VAL, .count = 1, .controls = &c };

	if (xioctl(fd, VIDIOC_G_EXT_CTRLS, &cs) < 0)
		return -1;
	*val = c.value;
	return 0;
}

static void put_fmt(const char *name, const struct v4l2_format *f)
{
	printf("\"%s\": {\"width\": %u, \"height\": %u, \"stride\": %u, \"size\": %u, \"fourcc\": \"%.4s\"}",
	       name, f->fmt.pix.width, f->fmt.pix.height, f->fmt.pix.bytesperline,
	       f->fmt.pix.sizeimage, (const char *)&f->fmt.pix.pixelformat);
}

static int cmd_info(const char *dev)
{
	struct v4l2_capability cap = {};
	struct v4l2_format f = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	struct v4l2_streamparm p = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	struct v4l2_query_ext_ctrl q = { .id = V4L2_CTRL_FLAG_NEXT_CTRL };
	int fd = open(dev, O_RDWR | O_CLOEXEC | O_NONBLOCK), first = 1;

	if (fd < 0)
		return fail("open");
	if (xioctl(fd, VIDIOC_QUERYCAP, &cap) < 0)
		return fail("querycap");
	printf("{\"ok\": true, \"driver\": \"%s\", \"card\": \"%s\", \"sizes\": [", cap.driver, cap.card);
	for (uint32_t i = 0; i < 64; i++) {
		struct v4l2_fmtdesc d = { .index = i, .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };

		if (xioctl(fd, VIDIOC_ENUM_FMT, &d) < 0)
			break;
		for (uint32_t j = 0; j < 64; j++) {
			struct v4l2_frmsizeenum s = { .index = j, .pixel_format = d.pixelformat };

			if (xioctl(fd, VIDIOC_ENUM_FRAMESIZES, &s) < 0)
				break;
			printf("%s{\"fourcc\": \"%.4s\", \"width\": %u, \"height\": %u, \"fps\": [",
			       first ? "" : ", ", (const char *)&d.pixelformat,
			       s.discrete.width, s.discrete.height);
			first = 0;
			for (uint32_t k = 0; k < 32; k++) {
				struct v4l2_frmivalenum v = { .index = k, .pixel_format = d.pixelformat,
							      .width = s.discrete.width, .height = s.discrete.height };

				if (xioctl(fd, VIDIOC_ENUM_FRAMEINTERVALS, &v) < 0)
					break;
				printf("%s%u", k ? ", " : "", v.discrete.denominator / (v.discrete.numerator ?: 1));
			}
			printf("]}");
		}
	}
	printf("], ");
	if (xioctl(fd, VIDIOC_G_FMT, &f) == 0) {
		put_fmt("current", &f);
		printf(", ");
	}
	if (xioctl(fd, VIDIOC_G_PARM, &p) == 0)
		printf("\"fps\": %u, ", p.parm.capture.timeperframe.denominator /
		       (p.parm.capture.timeperframe.numerator ?: 1));
	/* What a strict 1280x720 program is told, without changing anything. */
	memset(&f, 0, sizeof(f));
	f.type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
	f.fmt.pix.width = 1280;
	f.fmt.pix.height = 720;
	f.fmt.pix.pixelformat = V4L2_PIX_FMT_NV12;
	if (xioctl(fd, VIDIOC_TRY_FMT, &f) == 0) {
		put_fmt("asked_1280x720_got", &f);
		printf(", ");
	}
	printf("\"controls\": {");
	first = 1;
	while (xioctl(fd, VIDIOC_QUERY_EXT_CTRL, &q) == 0) {
		int v = 0;

		if (q.type != V4L2_CTRL_TYPE_CTRL_CLASS && ctrl_get(fd, q.id, &v) == 0) {
			printf("%s\"%s\": {\"id\": %u, \"value\": %d, \"default\": %lld, \"min\": %lld, \"max\": %lld, \"flags\": %u}",
			       first ? "" : ", ", q.name, q.id, v, (long long)q.default_value,
			       (long long)q.minimum, (long long)q.maximum, q.flags);
			first = 0;
		}
		q.id |= V4L2_CTRL_FLAG_NEXT_CTRL;
	}
	printf("}}\n");
	close(fd);
	return 0;
}

struct stats {
	double y_mean, y_p05, y_p50, y_p95, clip_hi, clip_lo, cb, cr;
	double noise_space, noise_time, sharp, bands;
};

/* Average brightness of each band of 8 rows, over the measured frames: mains flicker shows as a wave. */
#define ROWBIN 8
static double row_sum[8192 / ROWBIN], row_sq[8192 / ROWBIN];
static int row_frames;

static int cmp_f(const void *a, const void *b)
{
	float x = *(const float *)a, y = *(const float *)b;

	return (x > y) - (x < y);
}

#define BLK 32

/*
 * prev is the last frame's brightness plane, kept in memory only.
 * noise_space: Immerkaer's Laplacian noise estimate, 10th percentile of 32x32 blocks.
 * noise_time: frame to frame difference, 25th percentile of blocks, so movement
 *             in part of the picture does not count as noise.
 * bands: spread of the row averages' change between two frames, which is what
 *        mains flicker looks like on a rolling shutter.
 * sharp: 95th percentile of the blocks' mean absolute gradient.
 */
static void measure(const uint8_t *y, const uint8_t *uv, int w, int h, int stride,
		    uint8_t *prev, int have_prev, float *scratch, struct stats *s)
{
	uint64_t hist[256] = {}, n = 0, sum = 0, scb = 0, scr = 0;
	int bw = (w - 2) / BLK, bh = (h - 2) / BLK, nb = 0;
	float *lap = scratch, *tmp = scratch + bw * bh, *grad = scratch + 2 * bw * bh;
	double rows_mean = 0, rows_var = 0;
	float *rows = scratch + 3 * bw * bh;

	for (int r = 0; r < h; r += 2)
		for (int c = 0; c < w; c++)
			hist[y[r * stride + c]]++;
	for (int i = 0; i < 256; i++) {
		n += hist[i];
		sum += hist[i] * i;
	}
	s->y_mean = (double)sum / n;
	uint64_t acc = 0;
	s->y_p05 = s->y_p50 = s->y_p95 = -1;
	for (int i = 0; i < 256; i++) {
		acc += hist[i];
		if (s->y_p05 < 0 && acc * 20 >= n) s->y_p05 = i;
		if (s->y_p50 < 0 && acc * 2 >= n) s->y_p50 = i;
		if (s->y_p95 < 0 && acc * 20 >= n * 19) s->y_p95 = i;
	}
	uint64_t hi = 0, lo = 0;
	for (int i = 235; i < 256; i++) hi += hist[i];
	for (int i = 0; i <= 16; i++) lo += hist[i];
	s->clip_hi = (double)hi / n;
	s->clip_lo = (double)lo / n;

	n = 0;
	for (int r = 0; r < h / 2; r += 2)
		for (int c = 0; c + 1 < w; c += 2) {
			scb += uv[r * stride + c];
			scr += uv[r * stride + c + 1];
			n++;
		}
	s->cb = (double)scb / n;
	s->cr = (double)scr / n;

	for (int by = 0; by < bh; by++)
		for (int bx = 0; bx < bw; bx++, nb++) {
			uint32_t l = 0, t = 0, g = 0;

			for (int r = 1 + by * BLK; r < 1 + (by + 1) * BLK; r++) {
				const uint8_t *a = y + (r - 1) * stride + 1 + bx * BLK;
				const uint8_t *b = a + stride, *c = b + stride;
				const uint8_t *p = prev + (size_t)r * w + 1 + bx * BLK;

				for (int k = 0; k < BLK; k++) {
					int v = a[k - 1] - 2 * a[k] + a[k + 1]
						- 2 * b[k - 1] + 4 * b[k] - 2 * b[k + 1]
						+ c[k - 1] - 2 * c[k] + c[k + 1];
					l += abs(v);
					g += abs(b[k + 1] - b[k - 1]) + abs(c[k] - a[k]);
				}
				if (have_prev)
					for (int k = 0; k < BLK; k++)
						t += abs(b[k] - p[k]);
			}
			lap[nb] = l / (float)(BLK * BLK);
			tmp[nb] = t / (float)(BLK * BLK);
			grad[nb] = g / (float)(2 * BLK * BLK);
		}
	qsort(lap, nb, sizeof(*lap), cmp_f);
	qsort(tmp, nb, sizeof(*tmp), cmp_f);
	qsort(grad, nb, sizeof(*grad), cmp_f);
	s->noise_space = sqrt(M_PI / 2) / 6 * lap[nb / 10];
	s->noise_time = have_prev ? sqrt(M_PI) / 2 * tmp[nb / 4] : -1;
	s->sharp = grad[nb * 95 / 100];

	s->bands = -1;
	if (have_prev) {
		for (int r = 0; r < h; r++) {
			int32_t d = 0;

			for (int c = 0; c < w; c++)
				d += y[r * stride + c] - prev[(size_t)r * w + c];
			rows[r] = d / (float)w;
			rows_mean += rows[r];
		}
		rows_mean /= h;
		for (int r = 0; r < h; r++)
			rows_var += (rows[r] - rows_mean) * (rows[r] - rows_mean);
		s->bands = sqrt(rows_var / h);
	}
	for (int b = 0; b < h / ROWBIN; b++) {
		uint64_t t = 0;

		for (int r = b * ROWBIN; r < (b + 1) * ROWBIN; r++)
			for (int c = 0; c < w; c++)
				t += y[r * stride + c];
		double v = (double)t / (ROWBIN * w) - s->y_mean;
		row_sum[b] += v;
		row_sq[b] += v * v;
	}
	row_frames++;
	for (int r = 0; r < h; r++)
		memcpy(prev + (size_t)r * w, y + (size_t)r * stride, w);
}

struct frame {
	double ts, got;
	uint32_t seq;
	int bad, gain, exposure, measured;
	struct stats s;
};

static struct frame frames[MAX_FRAMES];

static int cmd_set(int argc, char **argv)
{
	struct v4l2_format f = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	struct v4l2_streamparm p = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	int fd = open(argv[2], O_RDWR | O_CLOEXEC | O_NONBLOCK);

	if (fd < 0)
		return fail("open");
	f.fmt.pix.width = atoi(argv[3]);
	f.fmt.pix.height = atoi(argv[4]);
	f.fmt.pix.pixelformat = V4L2_PIX_FMT_NV12;
	if (xioctl(fd, VIDIOC_S_FMT, &f) < 0)
		return fail("set format");
	p.parm.capture.timeperframe.numerator = 1;
	p.parm.capture.timeperframe.denominator = atoi(argv[5]);
	if (xioctl(fd, VIDIOC_S_PARM, &p) < 0)
		return fail("set rate");
	for (int i = 6; i < argc; i++) {
		struct v4l2_ext_control c = {};
		struct v4l2_ext_controls cs = { .which = V4L2_CTRL_WHICH_CUR_VAL, .count = 1, .controls = &c };
		char *eq = strchr(argv[i], '=');

		if (!eq)
			return 2;
		c.id = strtoul(argv[i], NULL, 0);
		c.value = atoi(eq + 1);
		if (xioctl(fd, VIDIOC_S_EXT_CTRLS, &cs) < 0)
			return fail("set control");
	}
	printf("{\"ok\": true, ");
	put_fmt("got", &f);
	printf("}\n");
	close(fd);
	return 0;
}

static int cmd_stream(const char *dev, int w, int h, int fps, double seconds, int every, double from)
{
	struct v4l2_format f = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	struct v4l2_streamparm p = { .type = V4L2_BUF_TYPE_VIDEO_CAPTURE };
	struct v4l2_requestbuffers rb = { .count = NBUF, .type = V4L2_BUF_TYPE_VIDEO_CAPTURE,
					  .memory = V4L2_MEMORY_MMAP };
	enum v4l2_buf_type type = V4L2_BUF_TYPE_VIDEO_CAPTURE;
	uint8_t *map[VIDEO_MAX_FRAME];
	size_t len[VIDEO_MAX_FRAME];
	double t_open = now_ms(CLOCK_MONOTONIC), t_opened, t_on, t_on_done, t_first = 0, t_end, t_off;
	double stats_cpu = 0, copy_ms = 0, cpu0, cpu1;
	struct rusage ru0, ru1;
	int fd, n = 0, have_prev = 0, timeouts = 0, last_measured = -2;
	uint8_t *prev;
	float *scratch;

	/* If anything hangs, the kernel ends this process and closes the camera. */
	alarm((unsigned)seconds + 20);
	fd = open(dev, O_RDWR | O_CLOEXEC);
	if (fd < 0)
		return fail("open");
	f.fmt.pix.width = w;
	f.fmt.pix.height = h;
	f.fmt.pix.pixelformat = V4L2_PIX_FMT_NV12;
	if (xioctl(fd, VIDIOC_S_FMT, &f) < 0)
		return fail("set format");
	p.parm.capture.timeperframe.numerator = 1;
	p.parm.capture.timeperframe.denominator = fps;
	if (xioctl(fd, VIDIOC_S_PARM, &p) < 0)
		return fail("set rate");
	if (f.fmt.pix.pixelformat != V4L2_PIX_FMT_NV12 || f.fmt.pix.width < 64 || f.fmt.pix.height < 64 ||
	    f.fmt.pix.bytesperline < f.fmt.pix.width ||
	    f.fmt.pix.sizeimage < f.fmt.pix.bytesperline * f.fmt.pix.height * 3 / 2) {
		errno = EPROTO;
		return fail("format");
	}
	if (xioctl(fd, VIDIOC_REQBUFS, &rb) < 0)
		return fail("buffers");
	for (uint32_t i = 0; i < rb.count; i++) {
		struct v4l2_buffer b = { .index = i, .type = type, .memory = V4L2_MEMORY_MMAP };

		if (xioctl(fd, VIDIOC_QUERYBUF, &b) < 0)
			return fail("query buffer");
		len[i] = b.length;
		map[i] = mmap(NULL, b.length, PROT_READ | PROT_WRITE, MAP_SHARED, fd, b.m.offset);
		if (map[i] == MAP_FAILED)
			return fail("map buffer");
		if (xioctl(fd, VIDIOC_QBUF, &b) < 0)
			return fail("queue buffer");
	}
	prev = malloc((size_t)f.fmt.pix.width * f.fmt.pix.height * 2);
	scratch = malloc(sizeof(float) * (3 * (f.fmt.pix.width / BLK + 1) * (f.fmt.pix.height / BLK + 1) +
					  f.fmt.pix.height));
	if (!prev || !scratch)
		return fail("memory");

	getrusage(RUSAGE_SELF, &ru0);
	cpu0 = now_ms(CLOCK_PROCESS_CPUTIME_ID);
	t_opened = t_on = now_ms(CLOCK_MONOTONIC);
	if (xioctl(fd, VIDIOC_STREAMON, &type) < 0)
		return fail("start");
	t_on_done = now_ms(CLOCK_MONOTONIC);
	t_end = t_on_done + seconds * 1e3;

	while (n < MAX_FRAMES && now_ms(CLOCK_MONOTONIC) < t_end) {
		struct v4l2_buffer b = { .type = type, .memory = V4L2_MEMORY_MMAP };
		struct pollfd pfd = { .fd = fd, .events = POLLIN };
		struct frame *fr = &frames[n];
		int r = poll(&pfd, 1, 3000);

		if (r == 0) {
			timeouts++;
			break;
		}
		if (r < 0 || (pfd.revents & POLLERR)) {
			timeouts += 100;
			break;
		}
		if (xioctl(fd, VIDIOC_DQBUF, &b) < 0) {
			timeouts += 1000;
			break;
		}
		fr->got = now_ms(CLOCK_MONOTONIC);
		if (!t_first)
			t_first = fr->got;
		fr->ts = b.timestamp.tv_sec * 1e3 + b.timestamp.tv_usec / 1e3;
		fr->seq = b.sequence;
		fr->bad = !!(b.flags & V4L2_BUF_FLAG_ERROR);
		if (every && fr->got - t_on_done >= from * 1e3) {
			int phase = n % every;

			/* Two frames in a row, so frame to frame noise is a true neighbour difference. */
			if (phase == 0 || (phase == 1 % every && every > 1) || every == 1) {
				double c0 = now_ms(CLOCK_THREAD_CPUTIME_ID);

				have_prev = last_measured == n - 1;
				/* -1: the driver does not report it on this chip. */
				fr->gain = fr->exposure = -1;
				ctrl_get(fd, V4L2_CID_GAIN, &fr->gain);
				ctrl_get(fd, V4L2_CID_EXPOSURE_ABSOLUTE, &fr->exposure);
				measure(map[b.index], map[b.index] + (size_t)f.fmt.pix.bytesperline * f.fmt.pix.height,
					f.fmt.pix.width, f.fmt.pix.height, f.fmt.pix.bytesperline,
					prev, have_prev, scratch, &fr->s);
				fr->measured = 1;
				last_measured = n;
				stats_cpu += now_ms(CLOCK_THREAD_CPUTIME_ID) - c0;
			}
		}
		if (n == 12 && !fr->measured) {
			/* How fast can the CPU read a camera buffer? Slow means uncached memory. */
			double c0 = now_ms(CLOCK_MONOTONIC);

			memcpy(prev, map[b.index], (size_t)f.fmt.pix.width * f.fmt.pix.height);
			copy_ms = now_ms(CLOCK_MONOTONIC) - c0;
		}
		n++;
		if (xioctl(fd, VIDIOC_QBUF, &b) < 0) {
			timeouts += 10000;
			break;
		}
	}
	cpu1 = now_ms(CLOCK_PROCESS_CPUTIME_ID);
	t_off = now_ms(CLOCK_MONOTONIC);
	xioctl(fd, VIDIOC_STREAMOFF, &type);
	double t_off_done = now_ms(CLOCK_MONOTONIC);
	getrusage(RUSAGE_SELF, &ru1);
	for (uint32_t i = 0; i < rb.count; i++)
		munmap(map[i], len[i]);
	rb.count = 0;
	xioctl(fd, VIDIOC_REQBUFS, &rb);
	close(fd);
	memset(prev, 0, (size_t)f.fmt.pix.width * f.fmt.pix.height * 2);

	printf("{\"ok\": %s, \"asked\": [%d, %d, %d], ", n > 0 && !timeouts ? "true" : "false", w, h, fps);
	put_fmt("got", &f);
	printf(", \"rate\": %u, \"stop_code\": %d, \"frames\": %d, \"t_start\": %.1f, \"t_stop\": %.1f, "
	       "\"open_ms\": %.1f, \"start_ms\": %.1f, \"first_frame_ms\": %.1f, \"stop_ms\": %.1f, "
	       "\"cpu_ms\": %.1f, \"stats_cpu_ms\": %.1f, \"user_ms\": %.1f, \"sys_ms\": %.1f, \"copy_ms\": %.3f, ",
	       p.parm.capture.timeperframe.denominator, timeouts, n, t_on, t_off_done, t_opened - t_open,
	       t_on_done - t_on, t_first ? t_first - t_on : -1, t_off_done - t_off, cpu1 - cpu0, stats_cpu,
	       (ru1.ru_utime.tv_sec - ru0.ru_utime.tv_sec) * 1e3 + (ru1.ru_utime.tv_usec - ru0.ru_utime.tv_usec) / 1e3,
	       (ru1.ru_stime.tv_sec - ru0.ru_stime.tv_sec) * 1e3 + (ru1.ru_stime.tv_usec - ru0.ru_stime.tv_usec) / 1e3,
	       copy_ms);
	printf("\"ts\": [");
	for (int i = 0; i < n; i++)
		printf("%s%.2f", i ? ", " : "", frames[i].ts - frames[0].ts);
	printf("], \"seq\": [");
	for (int i = 0; i < n; i++)
		printf("%s%u", i ? ", " : "", frames[i].seq);
	printf("], \"bad\": [");
	for (int i = 0, first = 1; i < n; i++)
		if (frames[i].bad) {
			printf("%s%d", first ? "" : ", ", i);
			first = 0;
		}
	printf("], \"rows\": [");
	for (int i = 0; row_frames && i < (int)f.fmt.pix.height / ROWBIN; i++)
		printf("%s%.3f", i ? ", " : "", row_sum[i] / row_frames);
	double rv = 0;
	for (int i = 0; row_frames && i < (int)f.fmt.pix.height / ROWBIN; i++) {
		double m = row_sum[i] / row_frames;

		rv += fmax(0, row_sq[i] / row_frames - m * m);
	}
	printf("], \"rows_drift\": %.4f, \"stats\": [", row_frames ? sqrt(rv / (f.fmt.pix.height / ROWBIN)) : -1.0);
	for (int i = 0, first = 1; i < n; i++) {
		const struct stats *s = &frames[i].s;

		if (!frames[i].measured)
			continue;
		printf("%s{\"n\": %d, \"gain\": %d, \"exposure_100us\": %d, \"y\": %.2f, \"p05\": %.0f, \"p50\": %.0f, "
		       "\"p95\": %.0f, \"clip_hi\": %.5f, \"clip_lo\": %.5f, \"cb\": %.2f, \"cr\": %.2f, "
		       "\"noise_space\": %.3f, \"noise_time\": %.3f, \"sharp\": %.3f, \"bands\": %.4f}",
		       first ? "" : ", ", i, frames[i].gain, frames[i].exposure, s->y_mean, s->y_p05, s->y_p50,
		       s->y_p95, s->clip_hi, s->clip_lo, s->cb, s->cr, s->noise_space, s->noise_time, s->sharp, s->bands);
		first = 0;
	}
	printf("]}\n");
	free(prev);
	free(scratch);
	return n > 0 && !timeouts ? 0 : 1;
}

int main(int argc, char **argv)
{
	/* If the script dies, this dies too and the kernel closes the camera. */
	prctl(PR_SET_PDEATHSIG, SIGKILL);
	if (argc == 3 && !strcmp(argv[1], "info"))
		return cmd_info(argv[2]);
	if (argc >= 6 && !strcmp(argv[1], "set"))
		return cmd_set(argc, argv);
	if (argc >= 8 && argc <= 9 && !strcmp(argv[1], "stream")) {
		int w = atoi(argv[3]), h = atoi(argv[4]), fps = atoi(argv[5]), every = atoi(argv[7]);
		double seconds = atof(argv[6]), from = argc > 8 ? atof(argv[8]) : 0;

		if (w < 64 || h < 64 || w > 8192 || h > 8192 || fps < 1 || fps > 120 || every < 0 ||
		    !(seconds > 0 && seconds <= 60))
			return 2;
		return cmd_stream(argv[2], w, h, fps, seconds, every, from);
	}
	fprintf(stderr, "usage: camstat info DEV | camstat stream DEV W H FPS SECONDS STATS_EVERY [FROM]\n");
	return 2;
}
