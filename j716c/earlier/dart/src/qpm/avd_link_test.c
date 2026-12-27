// SPDX-License-Identifier: GPL-2.0-only
/*
 * Virtual devices for an offline QEMU virt guest only. Actual Linux
 * device-core/runtime-PM transitions, no hardware, decoding or MMIO.
 */
#define pr_fmt(fmt) "AVD_LINK: " fmt
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/pm_runtime.h>
#include <linux/utsname.h>

#include "link_flags.h"

#define SUP "eye-mock-dart"
#define CON "eye-mock-decoder"
#define FULL (DL_FLAG_PM_RUNTIME | DL_FLAG_AUTOREMOVE_SUPPLIER | DL_FLAG_RPM_ACTIVE)
#define RPM (DL_FLAG_PM_RUNTIME | DL_FLAG_AUTOREMOVE_SUPPLIER)
#define NODE(label, pattern) \
	static struct property label##_prop = { .name = "compatible", \
		.value = (pattern), .length = sizeof(pattern) }; \
	static struct device_node label = { .properties = &label##_prop }

NODE(j716c, "apple,j716c\0apple,t6050\0apple,arm-platform");
NODE(other, "apple,j716s\0apple,t6050");
NODE(avd, "apple,t6050-avd\0apple,t8142-avd");
NODE(avd1, "apple,t6050-avd");
NODE(avd2, "apple,t8142-avd");
NODE(ave, "apple,t6050-ave\0apple,t8142-ave");
NODE(dart, "apple,t6050-dart\0apple,t8110-dart");
NODE(dart1, "apple,t6050-dart");
NODE(dart2, "apple,t8110-dart");

static int errors, checks;
static int probed, starts, stops, requests, releases;
static struct device *supplier;
static bool firmware;

#define VERIFY(cond) do { \
	checks++; \
	if (!(cond)) { errors++; pr_err("failure line=%d %s\n", __LINE__, #cond); } \
} while (0)

static int supplier_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	int ret;

	pm_runtime_get_noresume(dev);
	ret = pm_runtime_set_active(dev);
	if (ret) {
		pm_runtime_put_noidle(dev);
		return ret;
	}
	/* apple-dart is IRQ-safe, so exercise that path in the guest. */
	pm_runtime_irq_safe(dev);
	pm_runtime_enable(dev);
	pm_runtime_put_sync_suspend(dev);
	return 0;
}

static void disable(struct platform_device *pdev)
{
	pm_runtime_disable(&pdev->dev);
	pm_runtime_set_suspended(&pdev->dev);
}

static int supplier_up(struct device *dev)
{
	starts++;
	return 0;
}

static int supplier_down(struct device *dev)
{
	stops++;
	return 0;
}

static const struct dev_pm_ops supplier_pm = {
	RUNTIME_PM_OPS(supplier_down, supplier_up, NULL)
};

static struct platform_driver supplier_driver = {
	.probe = supplier_probe, .remove = disable,
	.driver = { .name = SUP, .pm = &supplier_pm },
};

static int consume(struct device *dev)
{
	int ret = pm_runtime_resume_and_get(dev);

	if (ret < 0)
		return ret;
	VERIFY(pm_runtime_active(dev));
	VERIFY(pm_runtime_active(supplier));
	VERIFY(atomic_read(&supplier->power.usage_count) > 0);
	return pm_runtime_put_sync_suspend(dev);
}

static int decoder_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	int ret;

	probed++;
	/* When a driver is present the core holds suppliers during ->probe. */
	VERIFY(pm_runtime_active(supplier));
	VERIFY(atomic_read(&supplier->power.usage_count) > 0);
	if (!firmware)
		return -ENODEV;
	pm_runtime_enable(dev);
	ret = consume(dev);
	if (ret < 0)
		disable(pdev);
	return ret < 0 ? ret : 0;
}

static int decoder_up(struct device *dev)
{
	requests++;
	VERIFY(pm_runtime_active(supplier));
	return 0;
}

static int decoder_down(struct device *dev)
{
	releases++;
	VERIFY(pm_runtime_active(supplier));
	return 0;
}

static const struct dev_pm_ops decoder_pm = {
	RUNTIME_PM_OPS(decoder_down, decoder_up, NULL)
};

static struct platform_driver decoder_driver = {
	.probe = decoder_probe, .remove = disable,
	.driver = { .name = CON, .pm = &decoder_pm },
};

static void expect_state(const char *name, const char *step, bool pinned)
{
	int i, count;

	for (i = 0; i < 200; i++) {
		if (pm_runtime_status_suspended(supplier) == !pinned)
			break;
		msleep(5);
	}
	pm_runtime_barrier(supplier);
	count = atomic_read(&supplier->power.usage_count);
	pr_info("%s %s active=%d usage=%d supplier_up=%d down=%d\n",
		name, step, pm_runtime_active(supplier), count, starts, stops);
	VERIFY(pm_runtime_status_suspended(supplier) == !pinned);
	VERIFY(count == (int)pinned);
}

static void scenario(const char *name, u32 flags, bool pinned)
{
	struct platform_device *sup, *con;
	struct device_link *link;
	int i, ret;

	probed = starts = stops = requests = releases = 0;
	sup = platform_device_register_simple(SUP, PLATFORM_DEVID_NONE, NULL, 0);
	VERIFY(!IS_ERR(sup));
	if (IS_ERR(sup))
		return;
	supplier = &sup->dev;
	VERIFY(supplier->driver == &supplier_driver.driver);
	if (!supplier->driver)
		goto out;
	con = platform_device_register_simple(CON, PLATFORM_DEVID_NONE, NULL, 0);
	VERIFY(!IS_ERR(con));
	if (IS_ERR(con))
		goto out;
	link = device_link_add(&con->dev, supplier, flags);
	VERIFY(link != NULL);
	if (!link)
		goto out_con;

	expect_state(name, "no-driver", pinned);
	/* No initial firmware, PM remains disabled. Try a second failed bind. */
	firmware = false;
	for (i = 1; i <= 2; i++) {
		ret = platform_driver_register(&decoder_driver);
		VERIFY(!ret);
		if (ret)
			goto out_con;
		VERIFY(probed == i);
		VERIFY(!con->dev.driver);
		platform_driver_unregister(&decoder_driver);
		expect_state(name, "no-firmware", pinned);
	}
	/* Simulate firmware arriving, without recreating the original link. */
	firmware = true;
	ret = platform_driver_register(&decoder_driver);
	VERIFY(!ret);
	if (ret)
		goto out_con;
	VERIFY(probed == 3);
	VERIFY(con->dev.driver == &decoder_driver.driver);
	if (con->dev.driver) {
		expect_state(name, "initialized", false);
		for (i = 0; i < 32; i++) {
			ret = consume(&con->dev);
			VERIFY(ret >= 0);
			if (ret < 0)
				break;
			VERIFY(pm_runtime_status_suspended(&con->dev));
		}
		VERIFY(requests == 33 && releases == requests);
		expect_state(name, "work-complete", false);
	}
	platform_driver_unregister(&decoder_driver);
	expect_state(name, "unbound", false);
out_con:
	platform_device_unregister(con);
out:
	platform_device_unregister(sup);
}

static int __init test_init(void)
{
	int ret;
	u32 selected;
	const struct device_node *boards[] = { &j716c, &other, NULL };
	const struct device_node *clients[] = { &avd, &avd1, &avd2, &ave, NULL };
	const struct device_node *iommus[] = { &dart, &dart1, &dart2, NULL };
	int i, j, k;

	if (strcmp(init_utsname()->release, "7.3.0") ||
	    !of_machine_is_compatible("linux,dummy-virt"))
		return -ENODEV;

	for (i = 0; i < ARRAY_SIZE(boards); i++)
		for (j = 0; j < ARRAY_SIZE(clients); j++)
			for (k = 0; k < ARRAY_SIZE(iommus); k++) {
				u32 f = apple_dart_consumer_link_flags(boards[i],
						clients[j], iommus[k], false);
				VERIFY(f == (i || j || k ? FULL : RPM));
				VERIFY(apple_dart_consumer_link_flags(boards[i],
					clients[j], iommus[k], true) == DL_FLAG_PM_RUNTIME);
			}
	ret = platform_driver_register(&supplier_driver);
	if (ret)
		return ret;
	scenario("baseline", FULL, true);
	selected = apple_dart_consumer_link_flags(&j716c, &avd, &dart, false);
	scenario("candidate", selected, false);
	platform_driver_unregister(&supplier_driver);
	pr_info("checks=%d errors=%d\n", checks, errors);
	return errors ? -EINVAL : 0;
}
module_init(test_init);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("QEMU only, J716c decoder supplier runtime PM exercise");
