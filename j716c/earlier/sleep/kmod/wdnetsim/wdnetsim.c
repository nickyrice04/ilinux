// SPDX-License-Identifier: GPL-2.0-only OR MIT
/*
 * wdnetsim: QEMU-only fault-injection bench for apple-sleep's opt-in s2idle WD2 net
 * (summit/sleep/patches/0001-*.patch). Never load it anywhere else: it replaces the platform
 * suspend ops and cannot be unloaded.
 *
 * It compiles the patch's own drivers/soc/apple/sleep-s2idle-wdt.h, with the WD defines,
 * the handoff globals, apple_sleep_wdt_active() and apple_sleep_wdt_end() extracted from the
 * patched sleep.c (tests/wdnet/extract.py), against:
 *
 *  - WD2 and routing-word registers in RAM, and an emulated WD2: a 100 ms hrtimer adds 2.4 M
 *    ticks to the count while IRQ_EN is set; at the alarm it latches IRQ_STATUS and, if the
 *    routing word's bits 5:4 are 01, does what the hardware does then: resets the machine
 *    (emergency_restart(), PSCI SYSTEM_RESET under QEMU, which keeps guest RAM);
 *  - platform suspend ops whose .begin and .end are apple-sleep's for s2idle. The PM core
 *    calls suspend_ops->begin(PM_SUSPEND_TO_IDLE) and ->end for s2idle when no s2idle ops
 *    are installed, as on the J716c without the net. .valid refuses every other state.
 *
 * With the net its ops would also park it across the idle loop, but s2idle_set_ops() is not
 * exported to modules; pm_test=devices, the stage that hung, never reaches the loop, and the
 * host model (tests/wdnet) covers parking.
 *
 * Parameters: s2idle_wdt_secs (the patch's, 0444; 0 leaves the net off, as by default).
 * debugfs wdnetsim/status: the emulated registers and what happened.
 */
#include <linux/bitfield.h>
#include <linux/bits.h>
#include <linux/debugfs.h>
#include <linux/device.h>
#include <linux/hrtimer.h>
#include <linux/io.h>
#include <linux/ktime.h>
#include <linux/minmax.h>
#include <linux/module.h>
#include <linux/moduleparam.h>
#include <linux/platform_device.h>
#include <linux/reboot.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/spinlock.h>
#include <linux/suspend.h>

/* What sleep-s2idle-wdt.h needs of struct apple_sleep and its SoC data */
struct apple_sleep_soc {
	bool wdt_wd1;
	bool no_wd2;
};

struct apple_sleep {
	struct device *dev;
	const struct apple_sleep_soc *soc;
	void __iomem *wdt;
	void __iomem *wdt_aux;
};

/* Exported by the real sleep.c through linux/soc/apple/sleep.h */
bool apple_sleep_wdt_active(struct device *dev);

#include "wdnet_extract.h"
#include "sleep-s2idle-wdt.h"

static const struct apple_sleep_soc sim_soc;	/* T6050: WD2 with a routing word */
static struct apple_sleep sim;
static u32 *wdt_mem, *aux_mem;
static struct platform_device *sim_pdev;
static struct hrtimer emu;
static ktime_t begun;
static unsigned int barks, begins, ends;
static struct dentry *dbg;

#define EMU_STEP_MS	100

static enum hrtimer_restart emu_tick(struct hrtimer *t)
{
	unsigned long flags;
	u32 ctl, alarm, count, route;
	u64 next;

	/* The net writes these under apple_sleep_wdt_lock: so does the emulated hardware. */
	spin_lock_irqsave(&apple_sleep_wdt_lock, flags);
	ctl = READ_ONCE(wdt_mem[WDT_WD2_CTL / 4]);
	if (ctl & WDT_WD2_CTL_IRQ_EN) {
		count = READ_ONCE(wdt_mem[WDT_WD2_COUNT / 4]);
		alarm = READ_ONCE(wdt_mem[WDT_WD2_ALARM / 4]);
		next = (u64)count + WDT_TICKS_PER_S / (1000 / EMU_STEP_MS);
		WRITE_ONCE(wdt_mem[WDT_WD2_COUNT / 4], (u32)min_t(u64, next, U32_MAX));
		if (next >= alarm && !(ctl & WDT_WD2_CTL_IRQ_STATUS)) {
			WRITE_ONCE(wdt_mem[WDT_WD2_CTL / 4], ctl | WDT_WD2_CTL_IRQ_STATUS);
			barks++;
			route = READ_ONCE(aux_mem[AON_WDT_SLEEP / 4]);
			if (FIELD_GET(GENMASK(5, 4), route) == 1) {
				pr_emerg("wdnetsim: WD2 bark routed to a cold reset, %lld ms after .begin\n",
					 ktime_ms_delta(ktime_get(), begun));
				emergency_restart();
			}
			pr_warn("wdnetsim: WD2 bark latched with routing %#x: no reset\n", route);
		}
	}
	spin_unlock_irqrestore(&apple_sleep_wdt_lock, flags);

	hrtimer_forward_now(t, ms_to_ktime(EMU_STEP_MS));
	return HRTIMER_RESTART;
}

/* apple_sleep_begin() for s2idle, as patched: the net only when asked for at boot */
static int sim_begin(suspend_state_t state)
{
	begins++;
	if (state == PM_SUSPEND_TO_IDLE && READ_ONCE(sleep_s2idle_net_ready)) {
		begun = ktime_get();
		apple_sleep_s2idle_net_begin(&sim);
	}
	return 0;
}

/* The net-only ops' .end: apple_sleep_end() has no WD2 work for s2idle, then the net's */
static void sim_end(void)
{
	ends++;
	apple_sleep_s2idle_net_end(&sim);
}

static int sim_valid(suspend_state_t state)
{
	return 0;
}

static const struct platform_suspend_ops sim_ops = {
	.valid = sim_valid,
	.begin = sim_begin,
	.end = sim_end,
};

/* The registered watchdog's restore: user space runs no watchdog in the bench */
static void sim_wdt_restore(void *data)
{
}

static int status_show(struct seq_file *m, void *v)
{
	unsigned long flags;
	u32 ctl, alarm, count, route;
	bool owned, net, parked;

	spin_lock_irqsave(&apple_sleep_wdt_lock, flags);
	ctl = READ_ONCE(wdt_mem[WDT_WD2_CTL / 4]);
	alarm = READ_ONCE(wdt_mem[WDT_WD2_ALARM / 4]);
	count = READ_ONCE(wdt_mem[WDT_WD2_COUNT / 4]);
	route = READ_ONCE(aux_mem[AON_WDT_SLEEP / 4]);
	owned = apple_sleep_wd2_owned;
	net = sleep_s2idle_net;
	parked = sleep_s2idle_net_parked;
	spin_unlock_irqrestore(&apple_sleep_wdt_lock, flags);

	seq_printf(m, "ready %d secs %u net %d parked %d owned %d\n",
		   sleep_s2idle_net_ready, sleep_s2idle_wdt_secs, net, parked, owned);
	seq_printf(m, "ctl %#x alarm %u count %u route %#x\n", ctl, alarm, count, route);
	seq_printf(m, "begins %u ends %u barks %u\n", begins, ends, barks);
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(status);

static int __init wdnetsim_init(void)
{
	int ret;

	wdt_mem = kzalloc(0x100, GFP_KERNEL);
	aux_mem = kzalloc(0x30, GFP_KERNEL);
	if (!wdt_mem || !aux_mem)
		goto nomem;
	/* Routing found at 10 (the sleep commit's) with other bits set: the net must keep them */
	aux_mem[AON_WDT_SLEEP / 4] = 0x2f;

	sim_pdev = platform_device_register_simple("wdnetsim", -1, NULL, 0);
	if (IS_ERR(sim_pdev)) {
		ret = PTR_ERR(sim_pdev);
		goto fail;
	}
	sim.dev = &sim_pdev->dev;
	sim.soc = &sim_soc;
	sim.wdt = (__force void __iomem *)wdt_mem;
	sim.wdt_aux = (__force void __iomem *)aux_mem;

	/* apple_wdt's registration, then the probe's choice */
	apple_sleep_wdt_dev = sim.dev;
	apple_sleep_wdt_restore = sim_wdt_restore;
	if (apple_sleep_s2idle_net_wanted(&sim)) {
		WRITE_ONCE(sleep_s2idle_net_ready, true);
		dev_info(sim.dev, "s2idle: lab safety net on, WD2 resets after %u s in device suspend or resume\n",
			 clamp(sleep_s2idle_wdt_secs, WDT_S2IDLE_MIN_SECS, WDT_S2IDLE_MAX_SECS));
	} else {
		dev_info(sim.dev, "s2idle: no safety net (s2idle_wdt_secs=0, the default)\n");
	}
	suspend_set_ops(&sim_ops);

	hrtimer_setup(&emu, emu_tick, CLOCK_MONOTONIC, HRTIMER_MODE_REL_HARD);
	hrtimer_start(&emu, ms_to_ktime(EMU_STEP_MS), HRTIMER_MODE_REL_HARD);
	dbg = debugfs_create_dir("wdnetsim", NULL);
	debugfs_create_file("status", 0400, dbg, NULL, &status_fops);
	return 0;

nomem:
	ret = -ENOMEM;
fail:
	kfree(wdt_mem);
	kfree(aux_mem);
	return ret;
}
module_init(wdnetsim_init);
/* No module_exit: the suspend ops and the emulated WD2 stay until the VM goes away. */

MODULE_DESCRIPTION("QEMU bench: apple-sleep s2idle WD2 net under device-phase faults");
MODULE_LICENSE("Dual MIT/GPL");
