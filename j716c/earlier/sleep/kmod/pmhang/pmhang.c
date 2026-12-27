// SPDX-License-Identifier: GPL-2.0-only
/*
 * pmhang: fault injection for the QEMU test bench only.
 *
 * Registers N platform devices "pmhang.<i>" whose system-sleep callbacks log
 * their phase. One of them can misbehave in one phase: wait forever in
 * uninterruptible sleep (a firmware acknowledgement that never comes), spin,
 * spin with interrupts off, oops (NULL dereference), or take a fixed time
 * and then succeed. With probe_hang=1 (load with async_probe=1) it also
 * registers a device whose asynchronous probe never finishes, which blocks
 * wait_for_device_probe() at the start of dpm_prepare: a suspend that stops
 * with no device callback in flight.
 *
 * Never load this on real hardware: it exists to make a device suspend hang.
 */
#include <linux/completion.h>
#include <linux/delay.h>
#include <linux/err.h>
#include <linux/irqflags.h>
#include <linux/module.h>
#include <linux/platform_device.h>
#include <linux/pm.h>
#include <linux/sched.h>
#include <linux/string.h>

#define PMHANG_MAX 16

static int devices = 3;
module_param(devices, int, 0444);
MODULE_PARM_DESC(devices, "number of test devices (1-16)");

static int hang_dev = -1;
module_param(hang_dev, int, 0444);
MODULE_PARM_DESC(hang_dev, "index of the misbehaving device, -1 for none");

static char *hang_phase = "suspend";
module_param(hang_phase, charp, 0444);
MODULE_PARM_DESC(hang_phase, "prepare suspend suspend_late suspend_noirq resume_noirq resume_early resume complete");

static char *hang_mode = "sleep";
module_param(hang_mode, charp, 0444);
MODULE_PARM_DESC(hang_mode, "sleep (D state forever), spin, spin_irqsoff, oops, delay");

static unsigned int delay_ms = 3000;
module_param(delay_ms, uint, 0444);
MODULE_PARM_DESC(delay_ms, "duration of the delay mode, then success");

static bool async;
module_param(async, bool, 0444);
MODULE_PARM_DESC(async, "allow asynchronous suspend and resume of the test devices");

static bool probe_hang;
module_param(probe_hang, bool, 0444);
MODULE_PARM_DESC(probe_hang, "add a device whose async probe never finishes (load with async_probe=1)");

static struct platform_device *pdevs[PMHANG_MAX];
static struct platform_device *probe_pdev;
static DECLARE_COMPLETION(never);
static DECLARE_COMPLETION(probe_release);

static void pmhang_misbehave(struct device *dev, const char *phase)
{
	dev_info(dev, "pmhang: misbehaving in %s (%s)\n", phase, hang_mode);
	if (!strcmp(hang_mode, "delay")) {
		msleep(delay_ms);
		dev_info(dev, "pmhang: delay of %u ms over in %s\n", delay_ms, phase);
	} else if (!strcmp(hang_mode, "spin")) {
		for (;;)
			cpu_relax();
	} else if (!strcmp(hang_mode, "spin_irqsoff")) {
		local_irq_disable();
		for (;;)
			cpu_relax();
	} else if (!strcmp(hang_mode, "oops")) {
		*(volatile int *)NULL = 1;
	} else {
		wait_for_completion(&never);
	}
}

static int pmhang_index(struct device *dev)
{
	return to_platform_device(dev)->id;
}

static int pmhang_step(struct device *dev, const char *phase)
{
	dev_info(dev, "pmhang: %s\n", phase);
	if (pmhang_index(dev) == hang_dev && !strcmp(phase, hang_phase))
		pmhang_misbehave(dev, phase);
	return 0;
}

static int pmhang_prepare(struct device *dev) { return pmhang_step(dev, "prepare"); }
static void pmhang_complete(struct device *dev) { pmhang_step(dev, "complete"); }
static int pmhang_suspend(struct device *dev) { return pmhang_step(dev, "suspend"); }
static int pmhang_resume(struct device *dev) { return pmhang_step(dev, "resume"); }
static int pmhang_suspend_late(struct device *dev) { return pmhang_step(dev, "suspend_late"); }
static int pmhang_resume_early(struct device *dev) { return pmhang_step(dev, "resume_early"); }
static int pmhang_suspend_noirq(struct device *dev) { return pmhang_step(dev, "suspend_noirq"); }
static int pmhang_resume_noirq(struct device *dev) { return pmhang_step(dev, "resume_noirq"); }

static const struct dev_pm_ops pmhang_pm_ops = {
	.prepare = pmhang_prepare,
	.complete = pmhang_complete,
	SET_SYSTEM_SLEEP_PM_OPS(pmhang_suspend, pmhang_resume)
	SET_LATE_SYSTEM_SLEEP_PM_OPS(pmhang_suspend_late, pmhang_resume_early)
	SET_NOIRQ_SYSTEM_SLEEP_PM_OPS(pmhang_suspend_noirq, pmhang_resume_noirq)
};

static int pmhang_probe(struct platform_device *pdev)
{
	if (async)
		device_enable_async_suspend(&pdev->dev);
	return 0;
}

static struct platform_driver pmhang_driver = {
	.probe = pmhang_probe,
	.driver = {
		.name = "pmhang",
		.pm = &pmhang_pm_ops,
	},
};

static int pmhang_probe_stuck(struct platform_device *pdev)
{
	dev_info(&pdev->dev, "pmhang: probe waits forever\n");
	wait_for_completion(&probe_release);
	return -ENODEV;
}

static struct platform_driver pmhang_stuck_driver = {
	.probe = pmhang_probe_stuck,
	.driver = {
		.name = "pmhang-stuck",
		.probe_type = PROBE_PREFER_ASYNCHRONOUS,
	},
};

static void pmhang_unregister(void)
{
	int i;

	for (i = 0; i < PMHANG_MAX; i++) {
		if (!IS_ERR_OR_NULL(pdevs[i]))
			platform_device_unregister(pdevs[i]);
		pdevs[i] = NULL;
	}
}

static int __init pmhang_init(void)
{
	int i, ret;

	if (devices < 1 || devices > PMHANG_MAX)
		return -EINVAL;
	ret = platform_driver_register(&pmhang_driver);
	if (ret)
		return ret;
	for (i = 0; i < devices; i++) {
		pdevs[i] = platform_device_register_simple("pmhang", i, NULL, 0);
		if (IS_ERR(pdevs[i])) {
			ret = PTR_ERR(pdevs[i]);
			pmhang_unregister();
			platform_driver_unregister(&pmhang_driver);
			return ret;
		}
	}
	if (probe_hang) {
		ret = platform_driver_register(&pmhang_stuck_driver);
		if (!ret) {
			probe_pdev = platform_device_register_simple("pmhang-stuck", 0, NULL, 0);
			if (IS_ERR(probe_pdev)) {
				ret = PTR_ERR(probe_pdev);
				probe_pdev = NULL;
				platform_driver_unregister(&pmhang_stuck_driver);
			}
		}
		if (ret) {
			pmhang_unregister();
			platform_driver_unregister(&pmhang_driver);
			return ret;
		}
	}
	pr_info("pmhang: %d devices, hang_dev=%d phase=%s mode=%s async=%d probe_hang=%d\n",
		devices, hang_dev, hang_phase, hang_mode, async, probe_hang);
	return 0;
}

static void __exit pmhang_exit(void)
{
	if (probe_hang) {
		complete_all(&probe_release);
		platform_device_unregister(probe_pdev);
		platform_driver_unregister(&pmhang_stuck_driver);
	}
	pmhang_unregister();
	platform_driver_unregister(&pmhang_driver);
}

module_init(pmhang_init);
module_exit(pmhang_exit);
MODULE_DESCRIPTION("Device PM fault injection for the summit/sleep QEMU bench");
MODULE_LICENSE("GPL");
