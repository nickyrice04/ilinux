// SPDX-License-Identifier: GPL-2.0-only OR MIT
/*
 * Host test for apple-sleep's s2idle WD2 safety net (patches/0001-*.patch).
 *
 * Compiles the patch's own drivers/soc/apple/sleep-s2idle-wdt.h, and apple_sleep_wdt_active()
 * and apple_sleep_wdt_end() as extracted from the patched sleep.c (run.sh), against:
 *  - a WD2 model: a 24 MHz count, the bark latching IRQ_STATUS (write 1 to clear) when IRQ_EN
 *    is set and count >= alarm, and a cold reset when the routing word's bits 5:4 are 01
 *    (apple_wdt.c's description of the "reconfig" SoCs);
 *  - apple_wdt: its .suspend/.resume, ping and sleep restore, each a no-op while sleep holds WD2;
 *  - the PM core's s2idle order from kernel/power/suspend.c (7.3): suspend_ops->begin (the PM
 *    core's fallback while the s2idle ops have no .begin), device suspend, pm_test=devices exit,
 *    late/noirq suspend, s2idle_ops->prepare_late, the idle loop, ->restore_early, resume, ->end.
 *
 * Scenarios cover healthy pm_test=devices and full s2idle runs, hangs in each phase, the net
 * off, user space running the watchdog, a deep sleep's net left held, and many cycles. Exit 0
 * when every check passes. Nothing here touches hardware.
 */
#include <stdarg.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint32_t u32;
typedef uint64_t u64;

#define __iomem
#define BIT(n)			(1UL << (n))
#define GENMASK(h, l)		(((~0UL) << (l)) & (~0UL >> (63 - (h))))
#define U32_MAX			((u32)~0U)
#define READ_ONCE(x)		(x)
#define clamp(v, lo, hi)	((v) < (lo) ? (lo) : (v) > (hi) ? (hi) : (v))
#define module_param_named(n, v, t, p)
#define MODULE_PARM_DESC(n, d)
#define EXPORT_SYMBOL_GPL(s)

static int failures, checks;
#define CHECK(cond, ...) do {							\
	checks++;								\
	if (!(cond)) {								\
		failures++;							\
		printf("  FAIL %s:%d: %s: ", __FILE__, __LINE__, #cond);	\
		printf(__VA_ARGS__);						\
		printf("\n");							\
	}									\
} while (0)

/* --- the kernel pieces sleep-s2idle-wdt.h and the extracted functions use --- */
struct device { const char *name; };
static char lastlog[256];
static int warns;
static void logmsg(const char *lvl, const char *fmt, ...)
{
	va_list ap;

	va_start(ap, fmt);
	vsnprintf(lastlog, sizeof(lastlog), fmt, ap);
	va_end(ap);
	if (!strcmp(lvl, "warn"))
		warns++;
	if (getenv("WDNET_VERBOSE"))
		printf("    [%s] %s", lvl, lastlog);
}
#define dev_info(d, ...)	logmsg("info", __VA_ARGS__)
#define dev_warn(d, ...)	logmsg("warn", __VA_ARGS__)

typedef struct { int held; } spinlock_t;
#define DEFINE_SPINLOCK(x)	spinlock_t x = { 0 }
#define spin_lock_irqsave(l, f) do {						\
	if ((l)->held) { printf("  FAIL: lock taken twice\n"); exit(2); }	\
	(l)->held = 1; (f) = 0;							\
} while (0)
#define spin_unlock_irqrestore(l, f) do { (void)(f); (l)->held = 0; } while (0)

struct apple_sleep_soc { bool wdt_wd1, no_wd2; };
struct apple_sleep {
	struct device *dev;
	const struct apple_sleep_soc *soc;
	void __iomem *wdt, *wdt_aux;
};

/* --- the WD2 model --- */
#define WD2_IRQ_EN	0x1u
#define WD2_STATUS	0x2u
#define WD2_RESET_EN	0x4u
static u32 wdt_regs[0x100 / 4], aux_regs[0x30 / 4];
static u64 wd2_count;		/* 24 MHz ticks, wider than the register so nothing wraps here */
static bool wd2_latched, machine_reset;
static double now_s, reset_at_s;
static const char *phase = "idle", *reset_phase;

static void *reg(void *base, unsigned int off) { return (char *)base + off; }

static void writel(u32 v, volatile void *addr)
{
	if (addr == reg(wdt_regs, 0x2c)) {
		if (v & WD2_STATUS)
			wd2_latched = false;
		wdt_regs[0x2c / 4] = v & (WD2_IRQ_EN | WD2_RESET_EN);
		return;
	}
	if (addr == reg(wdt_regs, 0x20))
		wd2_count = v;
	*(volatile u32 *)addr = v;
}

static u32 readl(const volatile void *addr)
{
	if (addr == reg(wdt_regs, 0x2c))
		return wdt_regs[0x2c / 4] | (wd2_latched ? WD2_STATUS : 0);
	if (addr == reg(wdt_regs, 0x20))
		return (u32)wd2_count;
	return *(const volatile u32 *)addr;
}

/* Time passes in 0.1 s steps; a routed bark resets the machine and ends the scenario. */
static void run_for(double secs)
{
	for (double t = 0; t < secs && !machine_reset; t += 0.1) {
		now_s += 0.1;
		wd2_count += 2400000;
		if ((wdt_regs[0x2c / 4] & WD2_IRQ_EN) && wd2_count >= wdt_regs[0x28 / 4]) {
			wd2_latched = true;
			if (((aux_regs[0x2c / 4] >> 4) & 3) == 1) {
				machine_reset = true;
				reset_at_s = now_s;
				reset_phase = phase;
			}
		}
	}
}

/* --- the code under test --- */
#include "wdnet_extract.h"	/* WDT_* and AON_WDT_SLEEP, the handoff globals and functions */
#include "sleep-s2idle-wdt.h"

/* --- apple_wdt, as drivers/watchdog/apple_wdt.c behaves on a "reconfig" SoC --- */
static struct device wdt_dev = { "28836c000.watchdog" }, sleep_dev = { "sleep" };
static bool user_wdt;		/* user space runs the watchdog (systemd RuntimeWatchdogSec) */
static unsigned int user_timeout = 30;

static void apple_wdt_wd2_arm(u32 ticks)
{
	writel(0, reg(wdt_regs, 0x2c));
	writel(U32_MAX, reg(wdt_regs, 0x24));
	writel(0, reg(wdt_regs, 0x20));
	writel(ticks, reg(wdt_regs, 0x28));
	writel(WD2_STATUS, reg(wdt_regs, 0x2c));
	aux_regs[0x2c / 4] = (aux_regs[0x2c / 4] & ~0x30u) | 0x10u;
	writel(WD2_IRQ_EN, reg(wdt_regs, 0x2c));
}

static void apple_wdt_sleep_restore(void *data)
{
	(void)data;
	if (user_wdt)
		apple_wdt_wd2_arm(user_timeout * 24000000u);
}

static void apple_wdt_suspend(void)
{
	if (apple_sleep_wdt_active(&wdt_dev))
		return;
	if (user_wdt)
		writel(0, reg(wdt_regs, 0x2c));
}

static void apple_wdt_resume(void)
{
	if (apple_sleep_wdt_active(&wdt_dev))
		return;
	if (user_wdt)
		apple_wdt_wd2_arm(user_timeout * 24000000u);
}

/* The watchdog daemon's keepalive, while user space runs */
static void user_ping(void)
{
	if (user_wdt && !apple_sleep_wdt_active(&wdt_dev))
		writel(0, reg(wdt_regs, 0x20));
}

/* --- apple-sleep and the PM core --- */
static const struct apple_sleep_soc t6050 = { 0 };
static struct apple_sleep sleep_s = { &sleep_dev, &t6050, wdt_regs, aux_regs };
static bool patched = true;	/* false: build 58 as shipped (no net for s2idle) */

/* The probe: the net's ops only when asked for at boot and WD2 can be routed */
static void probe(void)
{
	sleep_s2idle_net_ready = patched && apple_sleep_s2idle_net_wanted(&sleep_s);
}

/* What the PM core reaches: begin is gated in apple_sleep_begin, the rest are the net's ops */
static bool net_on(void)
{
	return patched && sleep_s2idle_net_ready;
}

enum pm_test { TEST_NONE, TEST_DEVICES, TEST_PLATFORM };
enum hang { HANG_NONE, HANG_SUSPEND, HANG_NOIRQ, HANG_RESUME, HANG_RESUME_EARLY };

struct run {
	enum pm_test test;
	enum hang hang;
	double suspend_s, noirq_s, idle_s, resume_noirq_s, resume_s;
};

#define FOREVER 3600.0

static bool stuck;	/* a hang that nothing reset: someone has to hold the power button */

/* One phase; false when the machine reset in it or hangs in it for good. */
static bool step(const char *ph, double secs, bool hang)
{
	phase = ph;
	run_for(hang ? FOREVER : secs);
	if (hang && !machine_reset)
		stuck = true;
	return !machine_reset && !stuck;
}

/* kernel/power/suspend.c's s2idle path; true when the machine came back on its own */
static bool s2idle(const struct run *r)
{
	if (net_on())		/* suspend_ops->begin(PM_SUSPEND_TO_IDLE) */
		apple_sleep_s2idle_net_begin(&sleep_s);
	apple_wdt_suspend();
	if (!step("dpm_suspend", r->suspend_s, r->hang == HANG_SUSPEND))
		return false;
	if (r->test == TEST_DEVICES) {
		if (!step("pm_test delay", 5, false))
			return false;
		goto resume_devices;
	}
	if (!step("dpm_suspend_noirq", r->noirq_s, r->hang == HANG_NOIRQ))
		return false;
	if (net_on())		/* s2idle_ops->prepare_late */
		apple_sleep_s2idle_net_park(&sleep_s);
	if (r->test != TEST_PLATFORM && !step("s2idle loop", r->idle_s, false))
		return false;
	if (net_on())		/* s2idle_ops->restore_early */
		apple_sleep_s2idle_net_unpark(&sleep_s);
	if (!step("dpm_resume_noirq", r->resume_noirq_s, r->hang == HANG_RESUME_EARLY))
		return false;
resume_devices:
	if (!step("dpm_resume", r->resume_s, r->hang == HANG_RESUME))
		return false;
	apple_wdt_resume();
	if (net_on())		/* s2idle_ops->end: apple_sleep_end(), then the net's */
		apple_sleep_s2idle_net_end(&sleep_s);
	phase = "running";
	return true;
}

static void reset_model(u32 route)
{
	memset(wdt_regs, 0, sizeof(wdt_regs));
	memset(aux_regs, 0, sizeof(aux_regs));
	aux_regs[0x2c / 4] = route;
	wd2_count = 0;
	wd2_latched = machine_reset = stuck = false;
	now_s = reset_at_s = 0;
	reset_phase = NULL;
	phase = "idle";
	warns = 0;
	user_wdt = false;
	patched = true;
	sleep_s2idle_wdt_secs = WDT_SUSPEND_SECS;	/* the lab opt-in: apple_sleep.s2idle_wdt_secs=120 */
	sleep_s2idle_net = sleep_s2idle_net_parked = false;
	apple_sleep_wd2_owned = false;
	apple_sleep_wdt_dev = &wdt_dev;
	apple_sleep_wdt_restore = apple_wdt_sleep_restore;
	apple_sleep_wdt_data = NULL;
	sleep_s.wdt_aux = aux_regs;
	sleep_s.soc = &t6050;
	probe();
}

static void clean_after(const char *name, u32 route)
{
	CHECK(!apple_sleep_wd2_owned, "%s: WD2 still held after .end", name);
	CHECK(!sleep_s2idle_net && !sleep_s2idle_net_parked, "%s: net state left", name);
	CHECK(!(readl(reg(wdt_regs, 0x2c)) & WD2_IRQ_EN) || user_wdt,
	      "%s: WD2 left armed with no user watchdog", name);
	CHECK(aux_regs[0x2c / 4] == route || user_wdt,
	      "%s: routing word %#x, was %#x", name, aux_regs[0x2c / 4], route);
}

static const struct run healthy_devices = { TEST_DEVICES, HANG_NONE, 2.0, 0, 0, 0, 3.0 };
static const struct run healthy_full = { TEST_NONE, HANG_NONE, 2.0, 0.5, 8 * 3600.0, 0.5, 3.0 };

static const char *rp(void)
{
	return reset_phase ? reset_phase : "none";
}

static void scenario(const char *name)
{
	printf("%s\n", name);
}

int main(void)
{
	struct run r;
	bool back;

	scenario("1 pm_test=devices, healthy: back, clean");
	reset_model(0x0);
	back = s2idle(&healthy_devices);
	CHECK(back && !machine_reset, "reset in a healthy devices test");
	clean_after("1", 0x0);
	CHECK(warns == 0, "warnings: %d", warns);

	scenario("2 pm_test=devices, hang in dpm_suspend: cold reset 120 s after .begin");
	reset_model(0x0);
	r = healthy_devices;
	r.hang = HANG_SUSPEND;
	back = s2idle(&r);
	CHECK(!back && machine_reset, "no reset");
	CHECK(reset_at_s >= 119.9 && reset_at_s <= 120.2, "reset at %.1f s", reset_at_s);
	CHECK(!strcmp(rp(), "dpm_suspend"), "in %s", rp());

	scenario("3 pm_test=devices, hang in dpm_resume: cold reset 120 s after .begin");
	reset_model(0x0);
	r = healthy_devices;
	r.hang = HANG_RESUME;
	back = s2idle(&r);
	CHECK(!back && machine_reset && reset_at_s <= 120.2, "reset %d at %.1f", machine_reset,
	      reset_at_s);
	CHECK(!strcmp(rp(), "dpm_resume"), "in %s", rp());

	scenario("4 build 58 as shipped, the same hang: no reset, the machine stays stuck");
	reset_model(0x0);
	patched = false;
	probe();
	r = healthy_devices;
	r.hang = HANG_SUSPEND;
	back = s2idle(&r);
	CHECK(!back && !machine_reset && stuck, "back %d reset %d stuck %d", back, machine_reset,
	      stuck);

	scenario("5 full s2idle, 8 h asleep, healthy: no reset in the idle loop, clean");
	reset_model(0x0);
	back = s2idle(&healthy_full);
	CHECK(back && !machine_reset, "reset in %s at %.1f s", rp(), reset_at_s);
	clean_after("5", 0x0);

	scenario("6 full s2idle, hang in noirq suspend: reset 120 s after .begin");
	reset_model(0x0);
	r = healthy_full;
	r.hang = HANG_NOIRQ;
	back = s2idle(&r);
	CHECK(!back && machine_reset && reset_at_s <= 120.2, "reset %d at %.1f", machine_reset,
	      reset_at_s);
	CHECK(!strcmp(rp(), "dpm_suspend_noirq"), "in %s", rp());

	scenario("7 full s2idle, hang in device resume after 8 h: reset 120 s after the loop");
	reset_model(0x0);
	r = healthy_full;
	r.hang = HANG_RESUME;
	back = s2idle(&r);
	CHECK(!back && machine_reset, "no reset");
	CHECK(reset_at_s - (2.0 + 0.5 + 8 * 3600.0) >= 119.9 &&
	      reset_at_s - (2.0 + 0.5 + 8 * 3600.0) <= 120.2,
	      "reset %.1f s after the loop", reset_at_s - (2.0 + 0.5 + 8 * 3600.0));

	scenario("8 full s2idle, hang in noirq resume: reset");
	reset_model(0x0);
	r = healthy_full;
	r.hang = HANG_RESUME_EARLY;
	back = s2idle(&r);
	CHECK(!back && machine_reset && !strcmp(rp(), "dpm_resume_noirq"), "phase %s", rp());

	scenario("9 pm_test=platform: parked and armed again at once, back, clean");
	reset_model(0x0);
	r = healthy_full;
	r.test = TEST_PLATFORM;
	back = s2idle(&r);
	CHECK(back && !machine_reset, "reset");
	clean_after("9", 0x0);

	scenario("10 the default, apple_sleep.s2idle_wdt_secs=0: no net ops, a hang stays stuck");
	reset_model(0x0);
	sleep_s2idle_wdt_secs = 0;
	probe();
	CHECK(!sleep_s2idle_net_ready, "net ops installed by default");
	apple_sleep_s2idle_net_begin(&sleep_s);	/* even if something reached it */
	CHECK(!apple_sleep_wd2_owned && !(wdt_regs[0x2c / 4] & WD2_IRQ_EN), "armed by default");
	sleep_s2idle_wdt_secs = 120;		/* a timeout, but no ops installed to park it */
	apple_sleep_s2idle_net_begin(&sleep_s);
	CHECK(!apple_sleep_wd2_owned && !(wdt_regs[0x2c / 4] & WD2_IRQ_EN),
	      "armed without the ops that park it");
	sleep_s2idle_wdt_secs = 0;
	r = healthy_devices;
	r.hang = HANG_SUSPEND;
	back = s2idle(&r);
	CHECK(!back && !machine_reset && stuck, "back %d reset %d stuck %d", back, machine_reset,
	      stuck);

	scenario("11 routing left at 10 (the sleep commit's): routed for the net, put back");
	reset_model(0x2f);
	back = s2idle(&healthy_devices);
	CHECK(back && !machine_reset, "reset");
	clean_after("11", 0x2f);
	reset_model(0x2f);
	r = healthy_devices;
	r.hang = HANG_SUSPEND;
	back = s2idle(&r);
	CHECK(!back && machine_reset, "no reset with the routing found at 10");

	scenario("12 user space runs the watchdog (30 s): the net's 120 s holds across the phases,");
	printf("   its own 30 s comes back after .end and its pings work again\n");
	reset_model(0x0);
	user_wdt = true;
	apple_wdt_wd2_arm(user_timeout * 24000000u);
	run_for(10);
	user_ping();
	r = healthy_devices;
	r.suspend_s = 40;	/* longer than the user's timeout, shorter than the net's */
	back = s2idle(&r);
	CHECK(back && !machine_reset, "reset in %s at %.1f s", rp(), reset_at_s);
	clean_after("12", 0x10);
	CHECK(wdt_regs[0x28 / 4] == user_timeout * 24000000u && (wdt_regs[0x2c / 4] & WD2_IRQ_EN),
	      "user watchdog not restored: alarm %u ctl %#x", wdt_regs[0x28 / 4], wdt_regs[0x2c / 4]);
	CHECK(((aux_regs[0x2c / 4] >> 4) & 3) == 1, "routing %#x", aux_regs[0x2c / 4]);
	for (int i = 0; i < 20; i++) {
		run_for(10);
		user_ping();
	}
	CHECK(!machine_reset, "pinged user watchdog reset the machine");
	run_for(31);
	CHECK(machine_reset && !strcmp(rp(), "running"), "unpinged user watchdog did not reset");

	scenario("13 user watchdog, full s2idle 8 h: nothing resets the idle loop");
	reset_model(0x0);
	user_wdt = true;
	apple_wdt_wd2_arm(user_timeout * 24000000u);
	back = s2idle(&healthy_full);
	CHECK(back && !machine_reset, "reset in %s at %.1f s", rp(), reset_at_s);
	CHECK(wdt_regs[0x2c / 4] & WD2_IRQ_EN, "user watchdog not back");

	scenario("14 a deep sleep's net still held: s2idle leaves it, and leaves it held");
	reset_model(0x10);
	apple_sleep_wd2_owned = true;
	writel(5u * 24000000u, reg(wdt_regs, 0x28));
	writel(WD2_IRQ_EN, reg(wdt_regs, 0x2c));
	r = healthy_devices;
	r.suspend_s = 1;
	r.resume_s = 1;
	back = s2idle(&r);
	CHECK(!back && machine_reset, "the held net did not fire");
	CHECK(warns == 1, "warnings %d", warns);
	reset_model(0x0);
	apple_sleep_wd2_owned = true;
	sleep_s.wdt_aux = aux_regs;
	apple_sleep_s2idle_net_begin(&sleep_s);
	apple_sleep_s2idle_net_end(&sleep_s);
	CHECK(apple_sleep_wd2_owned, "s2idle released a net it did not take");

	scenario("15 no routing word, or a WD1 SoC: no net, nothing touched");
	reset_model(0x0);
	sleep_s.wdt_aux = NULL;
	probe();
	CHECK(!sleep_s2idle_net_ready, "net ops without a routing word");
	back = s2idle(&healthy_devices);
	CHECK(back && !apple_sleep_wd2_owned && wdt_regs[0x28 / 4] == 0, "touched WD2");
	reset_model(0x0);
	{
		static const struct apple_sleep_soc wd1 = { .wdt_wd1 = true };

		sleep_s.soc = &wd1;
		probe();
		CHECK(!sleep_s2idle_net_ready, "net ops on a WD1 SoC");
		back = s2idle(&healthy_devices);
		CHECK(back && !apple_sleep_wd2_owned && wdt_regs[0x28 / 4] == 0, "touched WD2");
	}

	scenario("16 timeouts held to 10..178 s");
	reset_model(0x0);
	sleep_s2idle_wdt_secs = 3;
	r = healthy_devices;
	r.hang = HANG_SUSPEND;
	s2idle(&r);
	CHECK(machine_reset && reset_at_s >= 9.9 && reset_at_s <= 10.2, "reset at %.1f", reset_at_s);
	reset_model(0x0);
	sleep_s2idle_wdt_secs = 100000;
	s2idle(&r);
	CHECK(machine_reset && reset_at_s >= 177.9 && reset_at_s <= 178.2, "reset at %.1f",
	      reset_at_s);
	CHECK(wdt_regs[0x28 / 4] == 178u * 24000000u, "alarm %u", wdt_regs[0x28 / 4]);

	scenario("17 a bark with no reset (routing ignored): reported at the next step");
	reset_model(0x0);
	apple_sleep_s2idle_net_begin(&sleep_s);
	aux_regs[0x2c / 4] = 0x0;	/* something cleared the routing behind the net */
	step("dpm_suspend", 130, false);
	CHECK(!machine_reset && wd2_latched, "model");
	apple_sleep_s2idle_net_park(&sleep_s);
	CHECK(warns == 1 && strstr(lastlog, "device suspend"), "not reported: %s", lastlog);
	CHECK(!wd2_latched, "latched bark not cleared");
	apple_sleep_s2idle_net_unpark(&sleep_s);
	apple_sleep_s2idle_net_end(&sleep_s);
	CHECK(warns == 1, "spurious report");

	scenario("18 1000 healthy cycles, devices tests and full sleeps: no reset, no leak");
	reset_model(0x24);
	r = healthy_full;
	r.idle_s = 600;
	for (int i = 0; i < 1000 && !machine_reset; i++) {
		s2idle(i & 1 ? &healthy_devices : &r);
		run_for(60);
	}
	CHECK(!machine_reset, "reset in %s", rp());
	clean_after("18", 0x24);
	CHECK(warns == 0, "warnings %d", warns);

	printf("%d checks, %d failed\n", checks, failures);
	return failures ? 1 : 0;
}
