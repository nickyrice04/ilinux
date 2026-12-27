// SPDX-License-Identifier: GPL-2.0-only
/*
 * Run the upstream KUnit ps_* cases of one revision on the host, against the
 * decision code extracted from the same revision (generated.h). A minimal
 * KUnit: EXPECT records a failure and goes on, ASSERT ends the case.
 * Each case runs twice: at jiffies one minute after boot and just before a
 * jiffies wrap.
 */
#include "shim.h"

struct kunit {
	const char *name;
	int checks, failures;
	void *allocs[64];
	int nallocs;
};

static void kunit_note(struct kunit *t, bool ok, int line, const char *expr,
		       unsigned long long a, unsigned long long b)
{
	t->checks++;
	if (ok)
		return;
	t->failures++;
	printf("    # %s: line %d: %s (got %llu, want %llu)\n", t->name, line, expr, a, b);
}

#define KUNIT_EXPECT_EQ(t, a, b) do { unsigned long long _ka = (unsigned long long)(a), \
	_kb = (unsigned long long)(b); kunit_note(t, _ka == _kb, __LINE__, #a " == " #b, _ka, _kb); } while (0)
/* Every argument is evaluated exactly once: the code under test has side effects. */
#define KUNIT_EXPECT_TRUE(t, c) do { bool _kc = (c); \
	kunit_note(t, _kc, __LINE__, #c, _kc, 1); } while (0)
#define KUNIT_EXPECT_FALSE(t, c) do { bool _kc = (c); \
	kunit_note(t, !_kc, __LINE__, "!(" #c ")", _kc, 0); } while (0)
#define KUNIT_ASSERT_NOT_NULL(t, p) do { const void *_kp = (p); \
	kunit_note(t, _kp != NULL, __LINE__, #p " != NULL", _kp != NULL, 1); \
	if (!_kp) return; } while (0)
#define KUNIT_ASSERT_EQ(t, a, b) do { unsigned long long _ka = (unsigned long long)(a), \
	_kb = (unsigned long long)(b); kunit_note(t, _ka == _kb, __LINE__, #a " == " #b, _ka, _kb); \
	if (_ka != _kb) return; } while (0)

static void *kunit_kzalloc(struct kunit *t, size_t size, int gfp)
{
	void *p = calloc(1, size);

	(void)gfp;
	if (!p || t->nallocs == 64)
		shim_fail("kunit_kzalloc");
	t->allocs[t->nallocs++] = p;
	return p;
}

#define HARNESS_KUNIT 1		/* the KUnit cases in generated.h */
#include "generated.h"

static void data_counters_read(struct centauri_t6050_wifi *wifi,
			       struct net_device_stats *counters)
{
	(void)wifi;
	counters->rx_packets = counters->tx_packets = 0;
}

static int command(struct centauri_t6050_wifi *wifi, u32 id, const void *payload,
		   size_t size)
{
	(void)wifi; (void)id; (void)payload; (void)size;
	return 0;
}

#define HARNESS_CASE(fn) { #fn, fn },
static const struct { const char *name; void (*fn)(struct kunit *); } cases[] = {
	HARNESS_KUNIT_CASES
};

int main(void)
{
	/* 64-bit INITIAL_JIFFIES plus a minute, and two seconds before a wrap. */
	const unsigned long starts[] = { 4294967296UL - 300 * HZ + 60 * HZ, ULONG_MAX - 2 * HZ };
	int failed = 0, total = 0;

	for (size_t s = 0; s < sizeof(starts) / sizeof(starts[0]); s++) {
		for (size_t i = 0; i < sizeof(cases) / sizeof(cases[0]); i++) {
			struct kunit t = { .name = cases[i].name };

			jiffies = shim_jiffies0 = starts[s];
			shim_now_us = 0;
			cases[i].fn(&t);
			for (int k = 0; k < t.nallocs; k++)
				free(t.allocs[k]);
			total++;
			if (t.failures || !t.checks)
				failed++;
			printf("%s %zu - %s (jiffies %lu, %d checks)\n",
			       t.failures || !t.checks ? "not ok" : "ok", i + 1, t.name,
			       starts[s], t.checks);
		}
	}
	printf("# %d of %d case runs passed\n", total - failed, total);
	return failed ? 1 : 0;
}
