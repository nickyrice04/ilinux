/* Runs inside the test machine. Plays /t/scenes into the made-up trackpad and prints
 *   E  what the kernel driver reports (evdev)      L  what the installed libinput makes of it
 * with this Mac's own touchpad settings. Scene file: "S name", "P ms hex" (pad report), "K ms hex" (keyboard),
 * "Q name" (as S, but only a checksum of the kernel events is printed).                                        */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <glob.h>
#include <libinput.h>
#include <libudev.h>
#include <linux/input.h>
#include <poll.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

static int64_t now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec * 1000000LL + t.tv_nsec / 1000; }
static int64_t t0;
static int quiet;
static uint64_t sum;
static unsigned long count;

static int op(const char *p, int f, void *d) { (void)d; int fd = open(p, f); return fd < 0 ? -errno : fd; }
static void cl(int fd, void *d) { (void)d; close(fd); }
static const struct libinput_interface io = { op, cl };
static void lg(struct libinput *l, enum libinput_log_priority p, const char *f, va_list a)
{
	(void)l;
	char b[512];
	vsnprintf(b, sizeof(b), f, a);
	if (!quiet && (p > LIBINPUT_LOG_PRIORITY_DEBUG || strstr(b, "palm:")))
		printf("D %s%s", b, strchr(b, '\n') ? "" : "\n");
}

static int find(const char *want, char *path)
{
	glob_t g;
	glob("/dev/input/event*", 0, 0, &g);
	for (size_t i = 0; i < g.gl_pathc; i++) {
		char n[128] = "";
		int fd = open(g.gl_pathv[i], O_RDONLY | O_NONBLOCK);
		ioctl(fd, EVIOCGNAME(sizeof(n)), n);
		if (!strcmp(n, want)) { strcpy(path, g.gl_pathv[i]); return fd; }
		close(fd);
	}
	return -1;
}

static int slot, on[16], tool[16], touches;
static void note(unsigned type, unsigned code, int value)
{
	uint64_t v = (uint64_t)type << 48 | (uint64_t)code << 32 | (uint32_t)value;
	sum = (sum ^ v) * 0x100000001b3ULL; sum ^= sum >> 29; count++;
	if (!quiet) printf("E %u %u %d\n", type, code, value);
}

static void kernel_events(int fd)
{
	struct input_event e[64];
	ssize_t n;
	while ((n = read(fd, e, sizeof(e))) > 0)
		for (size_t i = 0; i < n / sizeof(*e); i++) {
			/* The kernel sends changes only. Track each slot, so that a label left over from an
			 * earlier touch cannot hide; number touches from the start of the scene. */
			if (e[i].type == EV_ABS && e[i].code == ABS_MT_SLOT) slot = e[i].value & 15;
			if (e[i].type == EV_ABS && e[i].code == ABS_MT_TRACKING_ID) { on[slot] = e[i].value >= 0; if (on[slot]) e[i].value = ++touches; }
			if (e[i].type == EV_ABS && e[i].code == ABS_MT_TOOL_TYPE) { tool[slot] = e[i].value; continue; }
			if (e[i].type == EV_SYN && e[i].code == SYN_REPORT)
				for (int k = 0; k < 16; k++)
					if (on[k] && tool[k]) note(99, k, tool[k]);
			note(e[i].type, e[i].code, e[i].value);
		}
}

static void desktop_events(struct libinput *li)
{
	struct libinput_event *e;
	libinput_dispatch(li);
	while ((e = libinput_get_event(li))) {
		enum libinput_event_type t = libinput_event_get_type(e);
		int ms = (now() - t0) / 1000;
		struct libinput_event_pointer *p = 0;
		struct libinput_event_gesture *g = 0;
		if (quiet) { libinput_event_destroy(e); continue; }
		switch (t) {
		case LIBINPUT_EVENT_POINTER_MOTION:
			p = libinput_event_get_pointer_event(e);
			printf("L %d move %.3f %.3f\n", ms, libinput_event_pointer_get_dx_unaccelerated(p), libinput_event_pointer_get_dy_unaccelerated(p));
			break;
		case LIBINPUT_EVENT_POINTER_BUTTON:
			p = libinput_event_get_pointer_event(e);
			printf("L %d button %#x %d\n", ms, libinput_event_pointer_get_button(p), libinput_event_pointer_get_button_state(p));
			break;
		case LIBINPUT_EVENT_POINTER_SCROLL_FINGER:
			p = libinput_event_get_pointer_event(e);
			printf("L %d scroll %.3f %.3f\n", ms,
			       libinput_event_pointer_has_axis(p, LIBINPUT_POINTER_AXIS_SCROLL_HORIZONTAL) ? libinput_event_pointer_get_scroll_value(p, LIBINPUT_POINTER_AXIS_SCROLL_HORIZONTAL) : 0,
			       libinput_event_pointer_has_axis(p, LIBINPUT_POINTER_AXIS_SCROLL_VERTICAL) ? libinput_event_pointer_get_scroll_value(p, LIBINPUT_POINTER_AXIS_SCROLL_VERTICAL) : 0);
			break;
		case LIBINPUT_EVENT_GESTURE_SWIPE_BEGIN: case LIBINPUT_EVENT_GESTURE_PINCH_BEGIN: case LIBINPUT_EVENT_GESTURE_HOLD_BEGIN:
		case LIBINPUT_EVENT_GESTURE_SWIPE_END: case LIBINPUT_EVENT_GESTURE_PINCH_END: case LIBINPUT_EVENT_GESTURE_HOLD_END:
			g = libinput_event_get_gesture_event(e);
			printf("L %d gesture %d fingers %d\n", ms, t, libinput_event_gesture_get_finger_count(g));
			break;
		case LIBINPUT_EVENT_GESTURE_SWIPE_UPDATE: case LIBINPUT_EVENT_GESTURE_PINCH_UPDATE:
			g = libinput_event_get_gesture_event(e);
			printf("L %d gmove %.3f %.3f\n", ms, libinput_event_gesture_get_dx_unaccelerated(g), libinput_event_gesture_get_dy_unaccelerated(g));
			break;
		default: break;
		}
		libinput_event_destroy(e);
	}
}

int main(void)
{
	char pad[300], kbd[300], line[4096];
	int fd = find("Apple MTP multi-touch", pad), kfd = find("Apple MTP keyboard", kbd), feed = open("/dev/feed", O_WRONLY);
	FILE *f = fopen("/t/scenes", "r");
	struct input_absinfo a;
	unsigned long bits[2] = { 0 };

	setvbuf(stdout, 0, _IOLBF, 0);
	printf("T pad=%d kbd=%d feed=%d\n", fd >= 0, kfd >= 0, feed >= 0);
	if (kfd < 0 || feed < 0) return 1;
	if (fd < 0) {	/* no trackpad driver: does the keyboard still type? */
		struct input_event e[8];
		uint8_t k[10] = { 1, 1, 0, 0, 4 }, u[10] = { 1, 1 };
		if (write(feed, k, 10) != 10 || write(feed, u, 10) != 10) return 1;
		usleep(50000);
		printf("T keyboard-events=%zd\n", read(kfd, e, sizeof(e)) / (ssize_t)sizeof(e[0]));
		return 0;
	}
	ioctl(fd, EVIOCGBIT(EV_ABS, sizeof(bits)), bits);
	printf("T abs=%lx tool_axis=%d\n", bits[0], (int)(bits[0] >> ABS_MT_TOOL_TYPE & 1));
	for (int c = 0; c < 64; c++)
		if (bits[0] >> c & 1 && !ioctl(fd, EVIOCGABS(c), &a))
			printf("T axis %#x min %d max %d fuzz %d flat %d res %d\n", c, a.minimum, a.maximum, a.fuzz, a.flat, a.resolution);

	struct libinput *li = libinput_path_create_context(&io, 0);
	libinput_log_set_handler(li, lg);
	libinput_log_set_priority(li, LIBINPUT_LOG_PRIORITY_DEBUG);
	struct libinput_device *d = libinput_path_add_device(li, pad), *k = libinput_path_add_device(li, kbd);
	printf("T libinput pad=%d kbd=%d\n", !!d, !!k);
	if (!d || !k) return 1;
	/* ~/.config/hypr/input.lua */
	libinput_device_config_tap_set_enabled(d, getenv("TAP") ? LIBINPUT_CONFIG_TAP_ENABLED : LIBINPUT_CONFIG_TAP_DISABLED);
	libinput_device_config_tap_set_drag_enabled(d, LIBINPUT_CONFIG_DRAG_DISABLED);
	libinput_device_config_click_set_method(d, LIBINPUT_CONFIG_CLICK_METHOD_CLICKFINGER);
	libinput_device_config_dwt_set_enabled(d, LIBINPUT_CONFIG_DWT_ENABLED);
	libinput_device_config_accel_set_speed(d, -0.25);
	printf("T dwt=%d tap=%d click=%d\n", libinput_device_config_dwt_get_enabled(d), libinput_device_config_tap_get_enabled(d), libinput_device_config_click_get_method(d));

	int64_t at = now() + 300000;
	t0 = at;
	while (fgets(line, sizeof(line), f)) {
		line[strcspn(line, "\n")] = 0;
		if (line[0] == 'S' || line[0] == 'Q') {
			/* let everything of the previous scene settle: a second of silence */
			at += 1500000;
			while (now() < at) { usleep(5000); kernel_events(fd); desktop_events(li); }
			if (quiet) printf("H %016llx %lu\n", (unsigned long long)sum, count);
			quiet = line[0] == 'Q'; sum = 0xcbf29ce484222325ULL; count = 0; touches = 0; t0 = at;
			printf("S %s\n", line + 2);
			continue;
		}
		int ms, off;
		if (sscanf(line + 2, "%d %n", &ms, &off) != 1) continue;
		uint8_t b[1024]; size_t n = 1;
		b[0] = line[0] == 'K';
		for (char *h = line + 2 + off; h[0] && h[1] && n < sizeof(b); h += 2) { unsigned x; sscanf(h, "%2x", &x); b[n++] = x; }
		at += ms * 1000;
		for (;;) {
			int64_t left = at - now();
			if (left <= 0) break;
			struct pollfd pf = { libinput_get_fd(li), POLLIN, 0 };
			struct timespec ts = { 0, left * 1000 };
			if (left > 900000) ts.tv_nsec = 900000000;
			if (ppoll(&pf, 1, &ts, 0) > 0) desktop_events(li);
		}
		if (write(feed, b, n) != (ssize_t)n) printf("T write failed %d\n", errno);
		kernel_events(fd);
		desktop_events(li);
	}
	at = now() + 1500000;
	while (now() < at) { usleep(5000); kernel_events(fd); desktop_events(li); }
	if (quiet) printf("H %016llx %lu\n", (unsigned long long)sum, count);
	printf("T done\n");
	return 0;
}
