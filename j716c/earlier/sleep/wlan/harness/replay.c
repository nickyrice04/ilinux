// SPDX-License-Identifier: GPL-2.0-only
/*
 * replay: deterministic, closed-loop replay of Wi-Fi traffic through the
 * T6050 power-save decision code of one revision.
 *
 * The decision code (ps_note() and its helpers, ps_worker(), ps_restart(),
 * ps_invalidate(), wifi_power_mgmt()) and the two data-path call sites come
 * verbatim from the revision (generated.h, made by extract_ps.py). Around it
 * the replay models, with the fixed parameters in P:
 *  - the data paths: net_transmit() calls the TX site under data_tx_lock, the
 *    RX poll calls the RX site under data_rx_lock, and data_counters_read()
 *    reports what they counted;
 *  - the firmware: command 7 (mode 0 power save, 3 awake) takes effect at the
 *    AP fw_cmd later; ps_worker() waits cmd_rtt for the answer while the data
 *    paths keep running; a restore can be refused on request;
 *  - the radio and the AP: while awake, frames go straight through. While the
 *    radio dozes, uplink first wakes it; unicast downlink waits for the next
 *    beacon (TIM), group traffic for the next DTIM beacon. With linger > 0
 *    (dynamic power save: the firmware stays awake that long after its own
 *    uplink, which also tells the AP to send what it holds) downlink that
 *    arrives in that time goes straight through;
 *  - the steps of alpha_suspend(), its callers, connect_worker() and
 *    roam_leave_locked() that touch power-save state, in source order
 *    (extract_ps.py checks that order in the revision);
 *  - traffic: seeded, closed-loop flows (a reply leaves only when its request
 *    got through, an ACK only when data arrived).
 * Same revision, scenario, seed and options: the same output, byte for byte.
 *
 *   replay --scenario NAME [--seed N] [--epoch boot|wrap] [--ps-user 0|1]
 *          [--unicast-ps-hold 0|1] [--wake-us N] [--linger-us N]
 *          [--fw-cmd-us N] [--cmd-rtt-us N] [--trace]
 *   replay --list
 * Output: one JSON object on stdout. Exit 0, or 2 with "violation" set when a
 * safety or liveness check fails, or 3 on a harness error.
 */
#include <math.h>
#include "shim.h"
#include "generated.h"

#ifndef HARNESS_REV
#define HARNESS_REV "unknown"
#endif

#define US(ms) ((unsigned long long)((ms) * 1000.0 + 0.5))
#define S(s) ((unsigned long long)((s) * 1000000.0 + 0.5))
#define TICK_US (1000000ULL / HZ)
/*
 * Whole-system cost of a radio kept awake, J716c: ~140 mW (7e0a6da12, continuous
 * ping) to ~262 mW (#5773, power save off versus on at idle).
 */
#define AWAKE_MW_LO 140.0
#define AWAKE_MW_HI 262.0

/*
 * Model parameters, microseconds (WLAN.md, "Model"). Calibrated so that 1 Hz
 * ping matches the published J716c medians: awake 2.8 ms (2.83, 2.90),
 * outbound in power save 6.8 ms (6.88, 7.31, 7.34), inbound ~60 ms (57.1,
 * 71.9, 71.4).
 */
static struct {
	unsigned long long bi;		/* beacon interval: 100 TU */
	long dtim;			/* DTIM period, beacons */
	unsigned long long tx_path;	/* host submit until the radio has it */
	unsigned long long rx_path;	/* radio until the host has it (IRQ, NAPI) */
	unsigned long long air;		/* one frame on the air, with access */
	unsigned long long wake;	/* dozing radio until it can transmit */
	unsigned long long retrieve;	/* TBTT until buffered frames flow */
	unsigned long long fw_cmd;	/* command 7 until the mode holds at the AP */
	unsigned long long cmd_rtt;	/* ps_worker() waits this long for the answer */
	unsigned long long linger;	/* firmware awake after its own uplink */
	unsigned long long wired;	/* AP to a wired host, one way */
} P = { 102400, 3, 600, 900, 150, 4000, 2000, 1500, 1000, 5000, 500 };

/* ---------------------------------------------------------------- rng */
struct rng { unsigned long long s; };

static unsigned long long rnext(struct rng *r)
{
	unsigned long long x = r->s;

	x ^= x >> 12;
	x ^= x << 25;
	x ^= x >> 27;
	r->s = x;
	return x * 2685821657736338717ULL;
}

static double runi(struct rng *r)
{
	return (double)(rnext(r) >> 11) * (1.0 / 9007199254740992.0);
}

/* Uniform in [lo, hi]. */
static unsigned long long rrange(struct rng *r, unsigned long long lo, unsigned long long hi)
{
	return lo + (unsigned long long)(runi(r) * (double)(hi - lo + 1));
}

static double rexp(struct rng *r, double mean)
{
	return -mean * log(1.0 - runi(r));
}

static double rnorm(struct rng *r)
{
	double u1 = 1.0 - runi(r), u2 = runi(r);

	return sqrt(-2.0 * log(u1)) * cos(2.0 * M_PI * u2);
}

static struct rng rng_for(unsigned long long seed, unsigned long long stream)
{
	struct rng r = { (seed + 1) * 0x9E3779B97F4A7C15ULL ^ (stream + 1) * 0xBF58476D1CE4E5B9ULL };

	if (!r.s)
		r.s = 1;
	for (int i = 0; i < 8; i++)
		rnext(&r);
	return r;
}

/* ------------------------------------------------------------ samples */
struct samples { double *v; size_t n, cap; };

static void sample(struct samples *s, unsigned long long us)
{
	if (s->n == s->cap) {
		s->cap = s->cap ? s->cap * 2 : 256;
		s->v = realloc(s->v, s->cap * sizeof(*s->v));
		if (!s->v)
			shim_fail("out of memory");
	}
	s->v[s->n++] = (double)us / 1000.0;
}

static int dcmp(const void *a, const void *b)
{
	double x = *(const double *)a, y = *(const double *)b;

	return (x > y) - (x < y);
}

/* Nearest-rank percentile of sorted samples. */
static double pct(const struct samples *s, double q)
{
	size_t k;

	if (!s->n)
		return 0;
	k = (size_t)ceil(q * (double)s->n);
	if (k < 1)
		k = 1;
	return s->v[k - 1];
}

/* ------------------------------------------------------------ packets */
enum pkind { PK_GROUP, PK_KA, PK_KA_R, PK_NTP, PK_NTP_R, PK_PING, PK_PING_R, PK_PING_IN,
	     PK_PONG, PK_UDP, PK_KEY, PK_ECHO, PK_ACK, PK_GAME, PK_VIDEO, PK_VIDEO_LAST,
	     PK_INPUT, PK_DNS, PK_DNS_R, PK_SYN, PK_SYNACK, PK_REQ, PK_DATA, PK_DATA_LAST,
	     PK_STREAM, PK_PROBE };

struct pkt {
	int flow, kind;
	bool group;
	unsigned long long tag;		/* start of what this frame measures */
	unsigned long long t_ap;	/* downlink: arrival at the AP */
};

static struct pkt *pk;
static size_t npk, cappk;

static int new_pkt(int flow, int kind, bool group, unsigned long long tag)
{
	if (npk == cappk) {
		cappk = cappk ? cappk * 2 : 4096;
		pk = realloc(pk, cappk * sizeof(*pk));
		if (!pk)
			shim_fail("out of memory");
	}
	pk[npk] = (struct pkt){ flow, kind, group, tag, 0 };
	return (int)npk++;
}

/* ------------------------------------------------------------- events */
enum etype { EV_HOST_TX, EV_RADIO_TX, EV_AP_RECV, EV_AP_ARRIVE, EV_HOST_RX, EV_BEACON,
	     EV_FW_MODE, EV_FLOW, EV_ACTION, EV_END };

struct event {
	unsigned long long t, seq;
	int type, flow, pkt;
	long arg;
};

static struct event *heap;
static size_t nheap, capheap;
static unsigned long long seqno;

static bool ev_less(const struct event *a, const struct event *b)
{
	return a->t < b->t || (a->t == b->t && a->seq < b->seq);
}

static void push(unsigned long long t, int type, int flow, int pkt, long arg)
{
	struct event e = { t, seqno++, type, flow, pkt, arg };
	size_t i;

	if (t < shim_now_us)
		shim_fail("event scheduled in the past");
	if (nheap == capheap) {
		capheap = capheap ? capheap * 2 : 4096;
		heap = realloc(heap, capheap * sizeof(*heap));
		if (!heap)
			shim_fail("out of memory");
	}
	i = nheap++;
	while (i && ev_less(&e, &heap[(i - 1) / 2])) {
		heap[i] = heap[(i - 1) / 2];
		i = (i - 1) / 2;
	}
	heap[i] = e;
}

static struct event pop(void)
{
	struct event top = heap[0], last = heap[--nheap];
	size_t i = 0;

	for (;;) {
		size_t c = 2 * i + 1;

		if (c >= nheap)
			break;
		if (c + 1 < nheap && ev_less(&heap[c + 1], &heap[c]))
			c++;
		if (!ev_less(&heap[c], &last))
			break;
		heap[i] = heap[c];
		i = c;
	}
	if (nheap)
		heap[i] = last;
	return top;
}

/* ------------------------------------------------------- driver state */
enum { MODE_PS = 0, MODE_CAM = 3 };

static struct centauri_t6050_wifi wifi_obj, *W = &wifi_obj;
static struct centauri_t6050_wifi *wiphy_slot;
static struct wiphy wiphy_obj = { &wiphy_slot };
static struct net_device netdev_obj;
/* Build 58's TX site ignores the destination, so these can go unused. */
static const u8 mac_unicast[ETH_ALEN] __aligned(2) __attribute__((unused)) =
	{ 0x02, 0x11, 0x22, 0x33, 0x44, 0x55 };
static const u8 mac_group[ETH_ALEN] __aligned(2) __attribute__((unused)) =
	{ 0x01, 0x00, 0x5e, 0x00, 0x00, 0xfb };

static bool asleep, in_worker, trace;
static unsigned long frozen_jiffies;
static unsigned long host_rx_frames, host_tx_frames, zero_jiffy_notes;
/* Last unicast frame the data paths saw, in awake time (sleep excluded, as jiffies). */
static unsigned long long last_unicast_us, slept_at;
static const char *scenario_name = "?";
static unsigned long long seed = 1;
static int ps_user_opt = 1, unicast_hold_opt;
static const char *epoch_name = "boot";

/* Radio, AP and accounting. */
static struct {
	int mode;			/* the mode the AP sees */
	bool ul_seen;
	unsigned long long cam_us, doze_awake_us, conn_us, ul_busy, dl_busy, last_ul_air;
	unsigned long long last_refusal, span_lo, span_hi;
	unsigned long cmd_awake, cmd_ps, refused, worker_cmd, beacon_wakes, tx_wakes;
	unsigned long dropped, mode_changes;
	long refuse_left;		/* refuse this many worker restores */
	int *uq, *gq;			/* AP buffers: unicast, group */
	size_t nuq, cuq, ngq, cgq;
} R;

static struct samples dl_delay;		/* every unicast downlink frame */

static void violation_at(const char *label, const char *what)
{
	printf("{\"rev\":\"%s\",\"scenario\":\"%s\",\"seed\":%llu,\"epoch\":\"%s\","
	       "\"violation\":\"%s%s%s\",\"t_s\":%.6f}\n",
	       HARNESS_REV, scenario_name, seed, epoch_name, what, label ? " after " : "",
	       label ? label : "", (double)shim_now_us / 1e6);
	exit(2);
}

static void violation(const char *what)
{
	violation_at(NULL, what);
}

static void data_counters_read(struct centauri_t6050_wifi *wifi,
			       struct net_device_stats *counters)
{
	(void)wifi;
	counters->rx_packets = host_rx_frames;
	counters->tx_packets = host_tx_frames;
}

static void block_for(unsigned long long us);

static int command(struct centauri_t6050_wifi *wifi, u32 id, const void *payload,
		   size_t size)
{
	u8 mode;

	if (wifi != W || id != 7 || size != 1)
		shim_fail("unexpected firmware command");
	mode = *(const u8 *)payload;
	if (mode != MODE_PS && mode != MODE_CAM)
		shim_fail("unexpected power-save mode");
	if (!wifi->configured || READ_ONCE(wifi->stopping))
		violation("command 7 without a running firmware");
	if (in_worker && (READ_ONCE(wifi->tx_paused) || READ_ONCE(wifi->transport_paused) ||
			  wifi->host_sleep_sent || asleep))
		violation("ps_worker sent command 7 while the transport was paused");
	if (in_worker && mode == MODE_PS && R.refuse_left > 0) {
		R.refuse_left--;
		R.refused++;
		R.last_refusal = shim_now_us;
		if (trace)
			fprintf(stderr, "%.6f command 7 mode 0 refused\n", (double)shim_now_us / 1e6);
		block_for(P.cmd_rtt);
		return -EIO;
	}
	if (mode == MODE_CAM)
		R.cmd_awake++;
	else
		R.cmd_ps++;
	if (in_worker)
		R.worker_cmd++;
	if (trace)
		fprintf(stderr, "%.6f command 7 mode %u (%s)\n", (double)shim_now_us / 1e6, mode,
			in_worker ? "ps_worker" : "cfg80211");
	push(shim_now_us + P.fw_cmd, EV_FW_MODE, -1, -1, mode);
	if (in_worker)
		block_for(P.cmd_rtt);
	return 0;
}

/* The radio is awake in [lo, hi) although the AP sees it in power save. */
static void awake_span(unsigned long long lo, unsigned long long hi)
{
	if (lo <= R.span_hi) {
		if (hi > R.span_hi)
			R.span_hi = hi;
	} else {
		R.span_lo = lo;
		R.span_hi = hi;
	}
}

/* Advance the clock; jiffies stand still while the host sleeps. */
static void set_time(unsigned long long t)
{
	if (t < shim_now_us)
		shim_fail("time went backwards");
	if (W->connected && !asleep) {
		R.conn_us += t - shim_now_us;
		if (R.mode == MODE_CAM) {
			R.cam_us += t - shim_now_us;
		} else if (R.span_hi > shim_now_us) {
			unsigned long long lo = shim_now_us > R.span_lo ? shim_now_us : R.span_lo;
			unsigned long long hi = t < R.span_hi ? t : R.span_hi;

			if (hi > lo)
				R.doze_awake_us += hi - lo;
		}
	}
	shim_now_us = t;
	if (!asleep)
		jiffies = shim_jiffies0 + (unsigned long)(t / TICK_US);
}

static void host_sleep(void)
{
	asleep = true;
	frozen_jiffies = jiffies;
	slept_at = shim_now_us;
}

static void host_wake(void)
{
	asleep = false;
	last_unicast_us += shim_now_us - slept_at;
	shim_jiffies0 = frozen_jiffies - (unsigned long)(shim_now_us / TICK_US);
	jiffies = frozen_jiffies;
}

/* ------------------------------------------------------- radio and AP */
static void qpush(int **q, size_t *n, size_t *cap, int v)
{
	if (*n == *cap) {
		*cap = *cap ? *cap * 2 : 64;
		*q = realloc(*q, *cap * sizeof(**q));
		if (!*q)
			shim_fail("out of memory");
	}
	(*q)[(*n)++] = v;
}

/* Downlink frames share the channel: one after another. */
static void deliver(int p, unsigned long long start)
{
	if (start < R.dl_busy)
		start = R.dl_busy;
	R.dl_busy = start + P.air;
	awake_span(shim_now_us, R.dl_busy);
	push(R.dl_busy + P.rx_path, EV_HOST_RX, pk[p].flow, p, 0);
}

static void release(int *q, size_t *n, unsigned long long start)
{
	for (size_t i = 0; i < *n; i++)
		deliver(q[i], start);
	*n = 0;
}

static bool awake_for_dl(void)
{
	return R.mode == MODE_CAM ||
	       (P.linger && R.ul_seen && shim_now_us - R.last_ul_air < P.linger);
}

static void fw_mode(int mode)
{
	if (mode == R.mode)
		return;
	R.mode = mode;
	R.mode_changes++;
	if (trace)
		fprintf(stderr, "%.6f radio %s\n", (double)shim_now_us / 1e6,
			mode == MODE_CAM ? "awake" : "power save");
	/* A PM=0 null frame tells the AP, which sends what it held. */
	if (mode == MODE_CAM && W->connected && !asleep)
		release(R.uq, &R.nuq, shim_now_us + P.air);
}

/*
 * The radio must not stay awake long after unicast traffic stopped. Bound:
 * the last busy sample comes up to PS_SAMPLE after the traffic, the release
 * up to PS_SAMPLE after PS_IDLE_TIME from there (build 58's worst case), plus
 * half a second for the command and the sampling grid.
 */
static void check_idle_hold(void)
{
	unsigned long long quiet = (unsigned long long)(PS_IDLE_TIME + 2 * PS_SAMPLE) * TICK_US +
				   S(0.5);

	if (!W->ps_user || !W->connected || asleep || R.mode != MODE_CAM)
		return;
	if (shim_now_us - last_unicast_us < quiet || shim_now_us < quiet ||
	    (R.last_refusal && shim_now_us - R.last_refusal < S(5)))
		return;
	violation("radio held awake with no unicast traffic");
}

static void beacon(long k)
{
	if (asleep || !W->connected)
		return;
	check_idle_hold();
	if (k % P.dtim == 0 && R.ngq)
		release(R.gq, &R.ngq, shim_now_us + P.air);
	if (R.mode != MODE_PS)
		return;
	R.beacon_wakes++;
	if (R.nuq)
		release(R.uq, &R.nuq, shim_now_us + P.retrieve);
}

/* -------------------------------------------------------------- flows */
enum fkind { FK_PROBE, FK_BG, FK_PING, FK_UDP, FK_TYPING, FK_GAMETICK, FK_STREAM, FK_WEB,
	     FK_BULK, FK_DLSTREAM };

struct flow {
	enum fkind kind;
	const char *name, *m0, *m1;
	bool inbound;
	unsigned long long t_start, t_end, interval, pps, load_start;
	struct rng rng;
	long words, chars, ack_token, data_seen;
	struct samples s[2];
};

#define MAX_FLOWS 8
static struct flow flows[MAX_FLOWS];
static int nflows;
static unsigned long long T_END;

static struct flow *add_flow(enum fkind kind, const char *name, unsigned long long t0,
			     unsigned long long t1)
{
	static const char *const names[][2] = {
		[FK_PROBE] = { NULL, NULL }, [FK_BG] = { NULL, NULL },
		[FK_PING] = { "rtt_ms", NULL }, [FK_UDP] = { "ul_ms", NULL },
		[FK_TYPING] = { "echo_ms", NULL }, [FK_GAMETICK] = { "dl_ms", "ul_ms" },
		[FK_STREAM] = { "frame_ms", "ul_ms" }, [FK_WEB] = { "page_ms", "dns_ms" },
		[FK_BULK] = { "dl_ms", NULL }, [FK_DLSTREAM] = { "dl_ms", NULL },
	};
	struct flow *f;

	if (nflows == MAX_FLOWS)
		shim_fail("too many flows");
	f = &flows[nflows];
	memset(f, 0, sizeof(*f));
	f->kind = kind;
	f->name = name;
	f->m0 = names[kind][0];
	f->m1 = names[kind][1];
	f->t_start = t0;
	f->t_end = t1;
	f->rng = rng_for(seed, (unsigned long long)nflows + 1);
	nflows++;
	return f;
}

static int fidx(const struct flow *f)
{
	return (int)(f - flows);
}

static void flow_at(struct flow *f, unsigned long long t, long arg)
{
	push(t, EV_FLOW, fidx(f), -1, arg);
}

static void send_ul(struct flow *f, int kind, unsigned long long tag, unsigned long long at)
{
	push(at, EV_HOST_TX, fidx(f), new_pkt(fidx(f), kind, false, tag), 0);
}

static void send_dl(struct flow *f, int kind, bool group, unsigned long long tag,
		    unsigned long long at)
{
	push(at, EV_AP_ARRIVE, fidx(f), new_pkt(fidx(f), kind, group, tag), 0);
}

static unsigned long long jitter(struct rng *r, unsigned long long base, unsigned long long j)
{
	return base - j + rrange(r, 0, 2 * j);
}

/* Keystroke gap inside a word: log-normal, median 160 ms, 60..600 ms. */
static unsigned long long key_gap(struct rng *r)
{
	double ms = 160.0 * exp(0.35 * rnorm(r));

	if (ms < 60)
		ms = 60;
	if (ms > 600)
		ms = 600;
	return US(ms);
}

static bool stream_low(const struct flow *f, unsigned long long now)
{
	return now >= f->t_start + S(40) && now < f->t_start + S(60);
}

static void flow_start(struct flow *f)
{
	struct rng *r = &f->rng;

	switch (f->kind) {
	case FK_PROBE:
		break;
	case FK_BG:	/* group discovery ~3/s, TCP keepalive every 30 s, NTP every 64 s */
		flow_at(f, f->t_start + US(rexp(r, 333.0)), 1);
		flow_at(f, f->t_start + rrange(r, 0, S(30)), 2);
		flow_at(f, f->t_start + rrange(r, 0, S(64)), 3);
		break;
	case FK_PING:
	case FK_UDP:
		flow_at(f, f->t_start + rrange(r, 0, f->interval), 1);
		break;
	case FK_TYPING:
		f->words = 6 + (long)rrange(r, 0, 8);
		f->chars = 2 + (long)rrange(r, 0, 7);
		flow_at(f, f->t_start + rrange(r, US(500), S(2)), 1);
		break;
	case FK_GAMETICK:	/* 64 Hz each way, independent clocks */
		flow_at(f, f->t_start + rrange(r, 0, 15625), 1);
		flow_at(f, f->t_start + rrange(r, 0, 15625), 2);
		break;
	case FK_STREAM:		/* 60 fps video down, 125 Hz input and 30 Hz feedback up */
		flow_at(f, f->t_start, 1);
		flow_at(f, f->t_start + rrange(r, 0, 8000), 2);
		flow_at(f, f->t_start + rrange(r, 0, 33333), 3);
		break;
	case FK_WEB:
		flow_at(f, f->t_start + rrange(r, S(1), S(5)), 1);
		break;
	case FK_BULK:
	case FK_DLSTREAM:
		flow_at(f, f->t_start, 1);
		break;
	}
}

static void flow_tick(struct flow *f, long arg)
{
	struct rng *r = &f->rng;
	unsigned long long now = shim_now_us, next;
	bool live = now < f->t_end;

	switch (f->kind) {
	case FK_PROBE:
		break;
	case FK_BG:
		if (!live)
			break;
		if (arg == 1) {
			send_dl(f, PK_GROUP, true, now, now);
			flow_at(f, now + 1 + US(rexp(r, 333.0)), 1);
		} else if (arg == 2) {
			send_ul(f, PK_KA, now, now);
			flow_at(f, now + S(30), 2);
		} else {
			send_ul(f, PK_NTP, now, now);
			flow_at(f, now + S(64), 3);
		}
		break;
	case FK_PING:
		if (!live)
			break;
		if (f->inbound)		/* a wired host pings the Mac */
			send_dl(f, PK_PING_IN, false, now, now + P.wired);
		else
			send_ul(f, PK_PING, now, now);
		flow_at(f, now + jitter(r, f->interval, 200), 1);
		break;
	case FK_UDP:			/* one datagram, no reply */
		if (!live)
			break;
		send_ul(f, PK_UDP, now, now);
		flow_at(f, now + jitter(r, f->interval, 200), 1);
		break;
	case FK_TYPING:
		if (arg != 1) {
			/* The delayed ACK of an echo, unless a keystroke carried it. */
			if (arg - 1000 == f->ack_token)
				send_ul(f, PK_ACK, now, now);
			break;
		}
		if (!live)
			break;
		send_ul(f, PK_KEY, now, now);
		f->ack_token++;
		next = key_gap(r);
		if (--f->chars <= 0) {
			if (--f->words > 0) {
				next += rrange(r, US(100), US(500));
			} else {
				f->words = 6 + (long)rrange(r, 0, 8);
				next = rrange(r, US(1500), S(6));
			}
			f->chars = 2 + (long)rrange(r, 0, 7);
		}
		flow_at(f, now + next, 1);
		break;
	case FK_GAMETICK:
		if (!live)
			break;
		if (arg == 1)
			send_ul(f, PK_GAME, now, now);
		else
			send_dl(f, PK_GAME, false, now, now);
		flow_at(f, now + jitter(r, 15625, 300), arg);
		break;
	case FK_STREAM:
		if (!live)
			break;
		if (arg == 1) {
			long n = stream_low(f, now) ? 4 : 20;

			for (long i = 0; i < n; i++)
				send_dl(f, i == n - 1 ? PK_VIDEO_LAST : PK_VIDEO, false, now,
					now + (unsigned long long)i * 40);
			flow_at(f, now + 16667, 1);
		} else {
			send_ul(f, PK_INPUT, now, now);
			flow_at(f, now + (arg == 2 ? 8000 : 33333), arg);
		}
		break;
	case FK_WEB:
		if (!live)
			break;
		f->load_start = now;
		f->data_seen = 0;
		send_ul(f, PK_DNS, now, now);
		flow_at(f, now + rrange(r, S(8), S(25)), 1);
		break;
	case FK_BULK:
		if (!live)
			break;
		send_dl(f, PK_DATA, false, now, now);
		flow_at(f, now + 1000000ULL / f->pps, 1);
		break;
	case FK_DLSTREAM:		/* UDP down only: a player fills its buffer, then plays */
		if (!live)
			break;
		if (arg == 1) {
			for (long i = 0; i < 200; i++) {
				unsigned long long at = now + (unsigned long long)i * 250;

				send_dl(f, PK_STREAM, false, at, at);
			}
			flow_at(f, now + 200 * 250 + f->interval, 2);
		} else {
			send_dl(f, PK_STREAM, false, now, now);
			flow_at(f, now + f->interval, 2);
		}
		break;
	}
}

/* An uplink frame reached the AP: the far end answers. */
static void flow_air(struct flow *f, int p)
{
	struct rng *r = &f->rng;
	unsigned long long now = shim_now_us, tag = pk[p].tag;

	switch (pk[p].kind) {
	case PK_KA:
		send_dl(f, PK_KA_R, false, tag, now + rrange(r, US(20), US(25)));
		break;
	case PK_NTP:
		send_dl(f, PK_NTP_R, false, tag, now + rrange(r, US(15), US(20)));
		break;
	case PK_PING:	/* the gateway answers in about a millisecond */
		send_dl(f, PK_PING_R, false, tag, now + rrange(r, 900, 1100));
		break;
	case PK_PONG:	/* back at the wired host */
		sample(&f->s[0], now + P.wired - tag);
		break;
	case PK_UDP:
		sample(&f->s[0], now - tag);
		break;
	case PK_KEY:	/* an SSH server 20 ms away echoes the key */
		send_dl(f, PK_ECHO, false, tag, now + rrange(r, US(20), US(24)));
		break;
	case PK_GAME:
	case PK_INPUT:
		sample(&f->s[1], now - tag);
		break;
	case PK_DNS:
		send_dl(f, PK_DNS_R, false, tag, now + rrange(r, US(12), US(18)));
		break;
	case PK_SYN:
		send_dl(f, PK_SYNACK, false, tag, now + rrange(r, US(20), US(30)));
		break;
	case PK_REQ: {
		long n = 80 + (long)rrange(r, 0, 1420);
		unsigned long long first = now + US(40);

		for (long i = 0; i < n; i++)
			send_dl(f, i == n - 1 ? PK_DATA_LAST : PK_DATA, false, tag,
				first + (unsigned long long)i * 250);
		break;
	}
	default:
		break;
	}
}

/* A downlink frame reached the host. */
static void flow_rx(struct flow *f, int p)
{
	unsigned long long now = shim_now_us, tag = pk[p].tag;

	switch (pk[p].kind) {
	case PK_PING_R:
	case PK_GAME:
	case PK_VIDEO_LAST:
	case PK_STREAM:
		sample(&f->s[0], now - tag);
		break;
	case PK_PING_IN:	/* the Mac answers at once */
		send_ul(f, PK_PONG, tag, now + 50);
		break;
	case PK_ECHO:
		sample(&f->s[0], now - tag);
		f->ack_token++;
		flow_at(f, now + US(40), 1000 + f->ack_token);
		break;
	case PK_DNS_R:
		sample(&f->s[1], now - f->load_start);
		send_ul(f, PK_SYN, tag, now + 100);
		break;
	case PK_SYNACK:
		send_ul(f, PK_REQ, tag, now + 100);
		break;
	case PK_DATA:
	case PK_DATA_LAST:
		if (f->kind == FK_BULK)
			sample(&f->s[0], now - tag);
		if (++f->data_seen % 2 == 0)
			send_ul(f, PK_ACK, tag, now + 50);
		if (pk[p].kind == PK_DATA_LAST)
			sample(&f->s[0], now - tag);
		break;
	default:
		break;
	}
}

/* ------------------------------------------- suspend, connect, actions */
enum aop { A_SUSPEND, A_ABORT_A, A_ABORT_B, A_RESUME, A_PS_OFF, A_PS_ON, A_DISCONNECT,
	   A_CONNECT, A_NOTE, A_PROBE, A_CHECK_HOLD, A_CHECK_PS, A_CHECK_PS_EXCH, A_MARK,
	   A_CHECK_NOCMD, A_REFUSE };
#define NOTE_RX 1	/* A_NOTE: one unicast frame received, then */
#define NOTE_TX 2	/* one unicast frame sent; no radio traffic */

struct action {
	double t_s;
	enum aop op;
	long arg;
	const char *label;
};

static const struct action *acts;
static size_t nacts;
static unsigned long cmd_mark;

/* alpha_resume_locked(): the steps that touch power-save state. */
static void resume_locked(struct centauri_t6050_wifi *wifi)
{
	wifi->host_sleep_sent = false;
	WRITE_ONCE(wifi->transport_paused, false);
	WRITE_ONCE(wifi->tx_paused, false);
}

/*
 * centauri_t6050_wifi_suspend() -> alpha_suspend(), in source order. abort 1:
 * the TX drain does not settle (out_unpause); abort 2: the transport refuses
 * to sleep after host sleep was sent (alpha_resume_locked()). Either way the
 * caller sees an error and calls ps_restart().
 */
static void suspend_steps(int abort)
{
	struct centauri_t6050_wifi *wifi = W;

	mutex_lock(&wifi->lock);
	WRITE_ONCE(wifi->tx_paused, true);
	mutex_unlock(&wifi->lock);
	cancel_delayed_work_sync(&wifi->ps_work);
	if (abort == 1) {
		mutex_lock(&wifi->lock);
		WRITE_ONCE(wifi->tx_paused, false);
		mutex_unlock(&wifi->lock);
		ps_restart(wifi);
		return;
	}
	mutex_lock(&wifi->lock);
	wifi->host_sleep_sent = true;
	WRITE_ONCE(wifi->transport_paused, true);
	mutex_unlock(&wifi->lock);
	cancel_delayed_work_sync(&wifi->ps_work);
	atomic_set(&wifi->HARNESS_PENDING, 0);
	if (abort == 2) {
		mutex_lock(&wifi->lock);
		resume_locked(wifi);
		mutex_unlock(&wifi->lock);
		ps_restart(wifi);
		return;
	}
#if HARNESS_SLEEP_CLEARS_UNICAST
	mutex_lock(&wifi->lock);
	wifi->ps_rx.last_unicast = 0;
	wifi->ps_tx.last_unicast = 0;
	mutex_unlock(&wifi->lock);
#endif
	host_sleep();
}

static struct flow *probe_flow;

static void action(long i)
{
	const struct action *a = &acts[i];
	struct centauri_t6050_wifi *wifi = W;

	switch (a->op) {
	case A_SUSPEND:
		suspend_steps(0);
		break;
	case A_ABORT_A:
		suspend_steps(1);
		break;
	case A_ABORT_B:
		suspend_steps(2);
		break;
	case A_RESUME:	/* centauri_t6050_wifi_resume() */
		host_wake();
		mutex_lock(&wifi->lock);
		resume_locked(wifi);
		mutex_unlock(&wifi->lock);
		ps_restart(wifi);
		break;
	case A_PS_OFF:
	case A_PS_ON:
		if (wifi_power_mgmt(&wiphy_obj, &netdev_obj, a->op == A_PS_ON, -1))
			shim_fail("wifi_power_mgmt failed");
		break;
	case A_DISCONNECT:	/* roam_leave_locked() */
		mutex_lock(&wifi->lock);
		WRITE_ONCE(wifi->connected, false);
		ps_invalidate(wifi);
		mutex_unlock(&wifi->lock);
		R.nuq = R.ngq = 0;	/* what the AP held is gone */
		break;
	case A_CONNECT:		/* connect_worker(), success */
		mutex_lock(&wifi->lock);
		ps_invalidate(wifi);
		WRITE_ONCE(wifi->connected, true);
		if (wifi->ps_suppressed)
			mod_delayed_work(system_percpu_wq, &wifi->ps_work, 0);
		mutex_unlock(&wifi->lock);
		break;
	case A_NOTE:
		if (!jiffies)
			zero_jiffy_notes++;
		if (a->arg & NOTE_RX) {
			spin_lock(&wifi->data_rx_lock);
			HARNESS_RX_NOTE(wifi, 1, true);
			spin_unlock(&wifi->data_rx_lock);
			host_rx_frames++;
		}
		if (a->arg & NOTE_TX) {
			spin_lock_bh(&wifi->data_tx_lock);
			HARNESS_TX_NOTE(wifi, mac_unicast);
			spin_unlock_bh(&wifi->data_tx_lock);
			host_tx_frames++;
		}
		last_unicast_us = shim_now_us;
		break;
	case A_PROBE:		/* 64 unicast frames: a burst for every revision */
		for (long k = 0; k < 64; k++)
			send_dl(probe_flow, PK_PROBE, false, shim_now_us,
				shim_now_us + (unsigned long long)k * 100);
		break;
	case A_CHECK_HOLD:	/* a burst's two-second hold is in effect */
		if (W->ps_user && W->connected && !(W->ps_suppressed && R.mode == MODE_CAM))
			violation_at(a->label, "a burst did not start a hold");
		break;
	case A_CHECK_PS:
		if (W->ps_suppressed || R.mode != (W->ps_user ? MODE_PS : MODE_CAM))
			violation_at(a->label, "radio not in the mode the user set");
		break;
	case A_CHECK_PS_EXCH:	/* the 100 ms exchange hold of the 95fa57581 lineage */
#if HARNESS_HAS_EXCHANGE
		if (W->ps_suppressed || R.mode != MODE_PS)
			violation_at(a->label, "an exchange hold outlived its exchange");
#endif
		break;
	case A_MARK:
		cmd_mark = R.worker_cmd;
		break;
	case A_CHECK_NOCMD:
		if (R.worker_cmd != cmd_mark)
			violation_at(a->label, "ps_worker sent commands with power save off");
		break;
	case A_REFUSE:
		R.refuse_left = a->arg;
		break;
	}
}

/* Checked after every event and every worker run. */
static void check_state(void)
{
	bool paused = READ_ONCE(W->tx_paused) || READ_ONCE(W->transport_paused) ||
		      W->host_sleep_sent;
	bool worker = W->ps_work.pending || W->ps_work.running;

	if (W->ps_suppressed && !W->ps_user)
		violation("a hold while power save is off");
	if (!asleep && W->ps_suppressed && W->connected && W->ps_user && !paused && !worker)
		violation("a hold with no worker left to end it");
}

static void handle(const struct event *e)
{
	struct flow *f = e->flow >= 0 ? &flows[e->flow] : NULL;
	int p = e->pkt;

	switch (e->type) {
	case EV_HOST_TX:	/* net_transmit() */
		if (asleep || !W->connected || READ_ONCE(W->tx_paused)) {
			R.dropped++;
			break;
		}
		spin_lock_bh(&W->data_tx_lock);
		if (!jiffies && !pk[p].group)
			zero_jiffy_notes++;
		HARNESS_TX_NOTE(W, pk[p].group ? mac_group : mac_unicast);
		spin_unlock_bh(&W->data_tx_lock);
		host_tx_frames++;
		if (!pk[p].group)
			last_unicast_us = shim_now_us;
		push(shim_now_us + P.tx_path, EV_RADIO_TX, e->flow, p, 0);
		break;
	case EV_RADIO_TX: {
		unsigned long long t = shim_now_us;
		bool dozing = R.mode != MODE_CAM;

		if (asleep || !W->connected) {
			R.dropped++;
			break;
		}
		if (dozing) {
			t += P.wake;
			R.tx_wakes++;
		}
		if (t < R.ul_busy)
			t = R.ul_busy;
		R.ul_busy = t + P.air;
		if (dozing)
			awake_span(shim_now_us, R.ul_busy);
		push(R.ul_busy, EV_AP_RECV, e->flow, p, 0);
		break;
	}
	case EV_AP_RECV:
		R.last_ul_air = shim_now_us;
		R.ul_seen = true;
		if (P.linger) {
			/* Dynamic power save: awake a while, and the AP sends what it held. */
			awake_span(shim_now_us, shim_now_us + P.linger);
			if (R.nuq && W->connected && !asleep)
				release(R.uq, &R.nuq, shim_now_us);
		}
		if (f)
			flow_air(f, p);
		break;
	case EV_AP_ARRIVE:
		pk[p].t_ap = shim_now_us;
		if (asleep || !W->connected) {
			R.dropped++;
			break;
		}
		if (awake_for_dl())
			deliver(p, shim_now_us);
		else if (pk[p].group)
			qpush(&R.gq, &R.ngq, &R.cgq, p);
		else
			qpush(&R.uq, &R.nuq, &R.cuq, p);
		break;
	case EV_HOST_RX:	/* the RX poll */
		if (asleep || !W->connected || READ_ONCE(W->transport_paused)) {
			R.dropped++;
			break;
		}
		host_rx_frames++;
		spin_lock(&W->data_rx_lock);
		if (!jiffies && !pk[p].group)
			zero_jiffy_notes++;
		HARNESS_RX_NOTE(W, 1, !pk[p].group);
		spin_unlock(&W->data_rx_lock);
		if (!pk[p].group) {
			last_unicast_us = shim_now_us;
			sample(&dl_delay, shim_now_us - pk[p].t_ap);
		}
		if (f)
			flow_rx(f, p);
		break;
	case EV_BEACON:
		push(shim_now_us + P.bi, EV_BEACON, -1, -1, e->arg + 1);
		beacon(e->arg);
		break;
	case EV_FW_MODE:
		fw_mode((int)e->arg);
		break;
	case EV_FLOW:
		flow_tick(f, e->arg);
		break;
	case EV_ACTION:
		action(e->arg);
		break;
	case EV_END:
		break;
	}
}

/*
 * What may run while ps_worker() waits for the firmware: the data paths, the
 * AP and the traffic. Whatever takes wifi->lock, and the checks, wait until
 * the worker is done.
 */
static bool nestable(const struct event *e)
{
	if (e->type == EV_END)
		return false;
	if (e->type != EV_ACTION)
		return true;
	return acts[e->arg].op == A_NOTE || acts[e->arg].op == A_PROBE;
}

static void block_for(unsigned long long us)
{
	unsigned long long end = shim_now_us + us;

	while (nheap && heap[0].t < end && nestable(&heap[0])) {
		struct event e = pop();

		set_time(e.t > shim_now_us ? e.t : shim_now_us);
		handle(&e);
	}
	set_time(end);
}

/* ---------------------------------------------------------- scenarios */
static struct flow *bg(void)
{
	return add_flow(FK_BG, "bg", 0, T_END);
}

static struct flow *ping(const char *name, double t0, double t1, double every_ms, bool in)
{
	struct flow *f = add_flow(FK_PING, name, S(t0), S(t1));

	f->interval = US(every_ms);
	f->inbound = in;
	return f;
}

static void sc_idle(void) { bg(); }
static void sc_ping1(void) { bg(); ping("ping", 1, T_END / 1e6, 1000, false); }
static void sc_pingin1(void) { bg(); ping("ping", 1, T_END / 1e6, 1000, true); }
static void sc_ping150(void) { bg(); ping("ping", 1, T_END / 1e6, 150, false); }
static void sc_ping50(void) { bg(); ping("ping", 1, 25, 50, false); }
static void sc_udp1(void) { bg(); add_flow(FK_UDP, "udp", S(1), T_END)->interval = S(1); }
/*
 * The same sends with no background. Added after the first full run (2026-12-21 07:12): there
 * 576754e89's 2 s hold per request and reply made the background's own exchanges (keepalive,
 * NTP) cost ~10% awake in udp-1hz and idle alike, which hid what the one-way sends cost.
 */
static void sc_udp1q(void) { add_flow(FK_UDP, "udp", S(1), T_END)->interval = S(1); }
static void sc_typing(void) { bg(); add_flow(FK_TYPING, "typing", S(1), T_END); }
static void sc_gametick(void) { bg(); add_flow(FK_GAMETICK, "game", S(1), S(110)); }
static void sc_stream(void) { bg(); add_flow(FK_STREAM, "stream", S(1), S(91)); }
static void sc_web(void) { bg(); add_flow(FK_WEB, "web", 0, T_END - S(5)); }
static void sc_bulk(void) { bg(); add_flow(FK_BULK, "bulk", S(5), S(35))->pps = 4000; }
static void sc_dlstream(void) { bg(); add_flow(FK_DLSTREAM, "dlstream", S(5), S(45))->interval = 6667; }
/* Scripted scenarios carry no random background, so their checks are exact. */
static void sc_wake(void) { add_flow(FK_GAMETICK, "game", S(2), S(12)); }

static void sc_refused(void)
{
	ping("ping", 1, 24, 200, false);
	add_flow(FK_TYPING, "typing", S(1), S(24));
	ping("ping2", 35, 60, 200, false);
}

static const struct action wake_acts[] = {
	{ 8.0, A_SUSPEND, 0, NULL },		/* during the game's hold */
	{ 20.0, A_RESUME, 0, NULL },
	{ 23.0, A_CHECK_PS, 0, "a resume" },
	{ 30.0, A_PROBE, 0, NULL },
	{ 30.4, A_CHECK_HOLD, 0, "a resume" },
	{ 40.0, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 40.000005, A_ABORT_A, 0, NULL },	/* cancels the worker the exchange queued */
	{ 45.0, A_PROBE, 0, NULL },
	{ 45.4, A_CHECK_HOLD, 0, "a suspend aborted before host sleep" },
	{ 55.0, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 55.000005, A_ABORT_B, 0, NULL },
	{ 60.0, A_PROBE, 0, NULL },
	{ 60.4, A_CHECK_HOLD, 0, "a suspend aborted after host sleep" },
	{ 65.0, A_PS_OFF, 0, NULL },
	{ 65.1, A_CHECK_PS, 0, "power save switched off" },
	{ 65.1, A_MARK, 0, NULL },
	{ 66.0, A_PROBE, 0, NULL },
	{ 66.5, A_CHECK_NOCMD, 0, "power save switched off" },
	{ 70.0, A_PS_ON, 0, NULL },
	{ 70.1, A_CHECK_PS, 0, "power save switched on" },
	{ 75.0, A_PROBE, 0, NULL },
	{ 75.3, A_DISCONNECT, 0, NULL },	/* during the probe's hold */
	{ 77.0, A_CONNECT, 0, NULL },
	{ 80.0, A_CHECK_PS, 0, "a reconnect" },
	{ 85.0, A_PROBE, 0, NULL },
	{ 85.4, A_CHECK_HOLD, 0, "a reconnect" },
	/* A send must not pair with a later reply across a setting change or a reconnect. */
	{ 90.0, A_NOTE, NOTE_TX, NULL },
	{ 90.01, A_PS_OFF, 0, NULL },
	{ 90.02, A_PS_ON, 0, NULL },
	{ 90.03, A_NOTE, NOTE_RX, NULL },
	{ 90.08, A_CHECK_PS, 0, "a send and a reply either side of a power-save change" },
	{ 93.0, A_NOTE, NOTE_TX, NULL },
	{ 93.01, A_DISCONNECT, 0, NULL },
	{ 93.02, A_CONNECT, 0, NULL },
	{ 93.03, A_NOTE, NOTE_RX, NULL },
	{ 93.08, A_CHECK_PS, 0, "a send and a reply either side of a reconnect" },
	/* An exchange while ps_worker() waits for the restore command (cmd_rtt). */
	{ 96.0, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 96.1005, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 98.0, A_PROBE, 0, NULL },
	{ 98.4, A_CHECK_HOLD, 0, "an exchange during a restore" },
	/* A late exchange extends a short hold by what is left of its 100 ms. */
	{ 101.0, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 101.09, A_NOTE, NOTE_RX | NOTE_TX, NULL },
	{ 101.195, A_CHECK_PS_EXCH, 0, "an exchange 90 ms into its hold" },
};

static const struct action refused_acts[] = {
	{ 5.0, A_REFUSE, 3, NULL },		/* the next three restores fail */
	{ 20.0, A_REFUSE, 1000000, NULL },	/* every restore fails */
	{ 25.0, A_DISCONNECT, 0, NULL },	/* while a refused hold is up */
	{ 27.0, A_REFUSE, 0, NULL },
	{ 28.0, A_CONNECT, 0, NULL },
	{ 33.0, A_CHECK_PS, 0, "a reconnect after refused restores" },
	{ 40.0, A_REFUSE, 3, NULL },
	{ 66.0, A_CHECK_PS, 0, "refused restores" },
};

static const struct scenario {
	const char *name;
	double seconds;
	void (*setup)(void);
	const struct action *acts;
	size_t nacts;
	bool scripted;		/* switches power save itself */
} scenarios[] = {
	{ "idle", 600, sc_idle, NULL, 0, false },
	{ "ping-1hz", 300, sc_ping1, NULL, 0, false },
	{ "ping-in-1hz", 300, sc_pingin1, NULL, 0, false },
	{ "ping-150ms", 120, sc_ping150, NULL, 0, false },
	{ "ping-50ms", 30, sc_ping50, NULL, 0, false },
	{ "udp-1hz", 300, sc_udp1, NULL, 0, false },
	{ "udp-1hz-quiet", 300, sc_udp1q, NULL, 0, false },
	{ "typing", 180, sc_typing, NULL, 0, false },
	{ "game-tick", 120, sc_gametick, NULL, 0, false },
	{ "game-stream", 120, sc_stream, NULL, 0, false },
	{ "web", 300, sc_web, NULL, 0, false },
	{ "bulk", 60, sc_bulk, NULL, 0, false },
	{ "dl-stream", 60, sc_dlstream, NULL, 0, false },
	{ "wake", 105, sc_wake, wake_acts, sizeof(wake_acts) / sizeof(wake_acts[0]), true },
	{ "refused", 70, sc_refused, refused_acts,
	  sizeof(refused_acts) / sizeof(refused_acts[0]), true },
};

/* ------------------------------------------------------------- output */
static void print_metric(const char *flow, const char *name, struct samples *s, bool *first)
{
	if (s->n)
		qsort(s->v, s->n, sizeof(*s->v), dcmp);
	printf("%s\"%s.%s\":{\"n\":%zu,\"p50\":%.3f,\"p95\":%.3f,\"p99\":%.3f,\"max\":%.3f}",
	       *first ? "" : ",", flow, name, s->n, pct(s, 0.50), pct(s, 0.95), pct(s, 0.99),
	       s->n ? s->v[s->n - 1] : 0.0);
	*first = false;
}

static void output(const struct scenario *sc)
{
	double cam = R.conn_us ? 100.0 * (double)R.cam_us / (double)R.conn_us : 0;
	double awake = R.conn_us ? 100.0 * (double)(R.cam_us + R.doze_awake_us) /
				   (double)R.conn_us : 0;
	bool first = true;

	printf("{\"rev\":\"%s\",\"scenario\":\"%s\",\"seed\":%llu,\"epoch\":\"%s\","
	       "\"ps_user\":%d,\"unicast_ps_hold\":%d,\"seconds\":%.0f,"
	       "\"model\":{\"bi_us\":%llu,\"dtim\":%ld,\"tx_path_us\":%llu,\"rx_path_us\":%llu,"
	       "\"air_us\":%llu,\"wake_us\":%llu,\"retrieve_us\":%llu,\"fw_cmd_us\":%llu,"
	       "\"cmd_rtt_us\":%llu,\"linger_us\":%llu,\"wired_us\":%llu},\"metrics\":{",
	       HARNESS_REV, sc->name, seed, epoch_name, ps_user_opt, unicast_hold_opt,
	       sc->seconds, P.bi, P.dtim, P.tx_path, P.rx_path, P.air, P.wake, P.retrieve,
	       P.fw_cmd, P.cmd_rtt, P.linger, P.wired);
	for (int i = 0; i < nflows; i++) {
		if (flows[i].m0)
			print_metric(flows[i].name, flows[i].m0, &flows[i].s[0], &first);
		if (flows[i].m1)
			print_metric(flows[i].name, flows[i].m1, &flows[i].s[1], &first);
	}
	print_metric("all", "dl_ms", &dl_delay, &first);
	printf("},\"cam_pct\":%.3f,\"awake_pct\":%.3f,\"est_mw_lo\":%.1f,\"est_mw_hi\":%.1f,"
	       "\"cmd_awake\":%lu,\"cmd_ps\":%lu,\"worker_cmds\":%lu,\"refused\":%lu,"
	       "\"worker_runs\":%lu,\"mode_changes\":%lu,\"beacon_wakes\":%lu,\"tx_wakes\":%lu,"
	       "\"dropped\":%lu,\"zero_jiffy_notes\":%lu}\n",
	       cam, awake, AWAKE_MW_LO * awake / 100.0, AWAKE_MW_HI * awake / 100.0,
	       R.cmd_awake, R.cmd_ps, R.worker_cmd, R.refused, W->ps_work.runs, R.mode_changes,
	       R.beacon_wakes, R.tx_wakes, R.dropped, zero_jiffy_notes);
}

static unsigned long long num(const char *s)
{
	char *end;
	unsigned long long v = strtoull(s, &end, 10);

	if (!*s || *end) {
		fprintf(stderr, "replay: not a number: %s\n", s);
		exit(3);
	}
	return v;
}

int main(int argc, char **argv)
{
	const struct scenario *sc = NULL;
	const char *name = NULL;
	struct rng br;

	for (int i = 1; i < argc; i++) {
		const char *a = argv[i], *v = i + 1 < argc ? argv[i + 1] : NULL;

		if (!strcmp(a, "--list")) {
			for (size_t k = 0; k < sizeof(scenarios) / sizeof(scenarios[0]); k++)
				printf("%s%s\n", scenarios[k].name,
				       scenarios[k].scripted ? " scripted" : "");
			return 0;
		} else if (!strcmp(a, "--trace")) {
			trace = true;
		} else if (v && !strcmp(a, "--scenario")) {
			name = v; i++;
		} else if (v && !strcmp(a, "--seed")) {
			seed = num(v); i++;
		} else if (v && !strcmp(a, "--epoch") && (!strcmp(v, "boot") || !strcmp(v, "wrap"))) {
			epoch_name = v; i++;
		} else if (v && !strcmp(a, "--ps-user") && (!strcmp(v, "0") || !strcmp(v, "1"))) {
			ps_user_opt = v[0] == '1'; i++;
		} else if (v && !strcmp(a, "--unicast-ps-hold") && (!strcmp(v, "0") || !strcmp(v, "1"))) {
			unicast_hold_opt = v[0] == '1'; i++;
		} else if (v && !strcmp(a, "--wake-us")) {
			P.wake = num(v); i++;
		} else if (v && !strcmp(a, "--linger-us")) {
			P.linger = num(v); i++;
		} else if (v && !strcmp(a, "--fw-cmd-us")) {
			P.fw_cmd = num(v); i++;
		} else if (v && !strcmp(a, "--cmd-rtt-us")) {
			P.cmd_rtt = num(v); i++;
		} else {
			fprintf(stderr, "replay: bad argument %s (see the header of replay.c)\n", a);
			return 3;
		}
	}
	for (size_t k = 0; name && k < sizeof(scenarios) / sizeof(scenarios[0]); k++)
		if (!strcmp(scenarios[k].name, name))
			sc = &scenarios[k];
	if (!sc) {
		fprintf(stderr, "replay: --scenario NAME required (--list)\n");
		return 3;
	}
	if (sc->scripted && !ps_user_opt) {
		fprintf(stderr, "replay: %s switches power save itself; it needs --ps-user 1\n", sc->name);
		return 3;
	}
#if HARNESS_HAS_UNICAST_PARAM
	unicast_ps_hold = unicast_hold_opt;
#else
	if (unicast_hold_opt) {
		fprintf(stderr, "replay: this revision has no unicast_ps_hold parameter\n");
		return 3;
	}
#endif
	scenario_name = sc->name;
	T_END = S(sc->seconds);
	/* 64-bit INITIAL_JIFFIES plus 30 s of uptime, or 20 s before a wrap. */
	shim_jiffies0 = !strcmp(epoch_name, "boot") ? 4294967296UL - 300UL * HZ + 30UL * HZ
						    : 0UL - 20UL * HZ;
	shim_now_us = 0;
	jiffies = shim_jiffies0;

	W->configured = true;
	INIT_DELAYED_WORK(&W->ps_work, ps_worker);
	wiphy_slot = W;
	R.mode = MODE_CAM;	/* awake while associating */

	probe_flow = add_flow(FK_PROBE, "probe", 0, 0);
	sc->setup();
	acts = sc->acts;
	nacts = sc->nacts;

	/* Associated at t=0, then cfg80211 sets power save (connect_worker()). */
	mutex_lock(&W->lock);
	ps_invalidate(W);
	WRITE_ONCE(W->connected, true);
	mutex_unlock(&W->lock);
	if (wifi_power_mgmt(&wiphy_obj, &netdev_obj, ps_user_opt, -1))
		shim_fail("wifi_power_mgmt failed at association");

	br = rng_for(seed, 0);
	push(rrange(&br, 0, P.bi - 1), EV_BEACON, -1, -1, 0);
	for (int i = 0; i < nflows; i++)
		flow_start(&flows[i]);
	for (size_t i = 0; i < nacts; i++)
		push(S(acts[i].t_s), EV_ACTION, -1, -1, (long)i);
	push(T_END, EV_END, -1, -1, 0);

	for (;;) {
		unsigned long long next = nheap ? heap[0].t : ~0ULL;
		struct event e;

		if (W->ps_work.pending && W->ps_work.ready_us <= next) {
			set_time(W->ps_work.ready_us < shim_now_us ? shim_now_us : W->ps_work.ready_us);
			in_worker = true;
			shim_run_if_due(&W->ps_work);
			in_worker = false;
			check_state();
			continue;
		}
		if (!nheap)
			break;
		/* An event that waited for the worker runs late, at the current time. */
		e = pop();
		set_time(e.t > shim_now_us ? e.t : shim_now_us);
		handle(&e);
		check_state();
		if (e.type == EV_END)
			break;
	}
	output(sc);
	return 0;
}
