// SPDX-License-Identifier: GPL-2.0
/*
 * Test only, for a virtual machine: a made-up Apple MTP trackpad and keyboard.
 * Registers the two HID devices the way dockchannel-hid does on the laptop
 * (same bus, ids, names, type and descriptor) and hands every write() on
 * /dev/feed to the HID core: first byte 0 = trackpad, 1 = keyboard, then the report.
 */
#include <linux/fs.h>
#include <linux/hid.h>
#include <linux/miscdevice.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/uaccess.h>

/* The laptop's own trackpad descriptor (report_descriptor in sysfs). */
static const u8 pad_desc[] = {
	0x05, 0x01, 0x09, 0x02, 0xa1, 0x01, 0x09, 0x01, 0xa1, 0x00, 0x05, 0x09, 0x19, 0x01, 0x29, 0x03,
	0x15, 0x00, 0x25, 0x01, 0x85, 0x02, 0x95, 0x03, 0x75, 0x01, 0x81, 0x02, 0x95, 0x01, 0x75, 0x05,
	0x81, 0x01, 0x05, 0x01, 0x09, 0x30, 0x09, 0x31, 0x15, 0x81, 0x25, 0x7f, 0x75, 0x08, 0x95, 0x02,
	0x81, 0x06, 0x95, 0x04, 0x75, 0x08, 0x81, 0x01, 0x76, 0x00, 0x40, 0x95, 0x02, 0xb1, 0x01, 0xc0,
	0xc0, 0x05, 0x0d, 0x09, 0x05, 0xa1, 0x01, 0x06, 0x00, 0xff, 0x09, 0x0c, 0x15, 0x00, 0x26, 0xff,
	0x00, 0x75, 0x08, 0x95, 0x10, 0x85, 0x3f, 0x81, 0x22, 0xc0, 0x06, 0x00, 0xff, 0x09, 0x0c, 0xa1,
	0x01, 0x06, 0x00, 0xff, 0x09, 0x0c, 0x15, 0x00, 0x26, 0xff, 0x00, 0x85, 0x44, 0x75, 0x08, 0x96,
	0xd7, 0x06, 0x81, 0x00, 0xc0,
};
/* A plain boot keyboard with report id 1. */
static const u8 kbd_desc[] = {
	0x05, 0x01, 0x09, 0x06, 0xa1, 0x01, 0x85, 0x01, 0x05, 0x07, 0x19, 0xe0, 0x29, 0xe7, 0x15, 0x00,
	0x25, 0x01, 0x75, 0x01, 0x95, 0x08, 0x81, 0x02, 0x95, 0x06, 0x75, 0x08, 0x15, 0x00, 0x25, 0x65,
	0x19, 0x00, 0x29, 0x65, 0x81, 0x00, 0xc0,
};
static struct hid_device *dev[2];

static int f_parse(struct hid_device *h)
{
	return h->type == HID_TYPE_SPI_MOUSE ? hid_parse_report(h, pad_desc, sizeof(pad_desc)) :
					       hid_parse_report(h, kbd_desc, sizeof(kbd_desc));
}
static int f_start(struct hid_device *h) { return 0; }
static void f_stop(struct hid_device *h) { }
static int f_open(struct hid_device *h) { return 0; }
static void f_close(struct hid_device *h) { }

static int f_request(struct hid_device *h, unsigned char id, __u8 *buf, size_t len,
		     unsigned char rtype, int reqtype)
{
	/* Pad size: 155.6 x 96.2 mm, 100 units a millimetre. */
	static const __le32 mm[2] = { cpu_to_le32(15560), cpu_to_le32(9620) };
	static const __le16 lim[4] = { cpu_to_le16(-7780), cpu_to_le16(-60),
				       cpu_to_le16(7780), cpu_to_le16(9560) };

	if (reqtype != HID_REQ_GET_REPORT)
		return len;
	if (h->type != HID_TYPE_SPI_MOUSE || id != 0xd9 || len < 17)
		return -EIO;
	buf[0] = id;
	memcpy(buf + 1, mm, 8);
	memcpy(buf + 9, lim, 8);
	return 17;
}

static const struct hid_ll_driver ll = {
	.parse = f_parse, .start = f_start, .stop = f_stop, .open = f_open, .close = f_close,
	.raw_request = f_request,
};

static ssize_t feed_write(struct file *f, const char __user *u, size_t n, loff_t *o)
{
	u8 b[1024];
	unsigned long flags;

	if (n < 2 || n > sizeof(b) || copy_from_user(b, u, n) || b[0] > 1)
		return -EINVAL;
	local_irq_save(flags);
	hid_input_report(dev[b[0]], HID_INPUT_REPORT, b + 1, n - 1, 1);
	local_irq_restore(flags);
	return n;
}
static const struct file_operations fops = { .owner = THIS_MODULE, .write = feed_write };
static struct miscdevice misc = { .minor = MISC_DYNAMIC_MINOR, .name = "feed", .fops = &fops };

static int feed_probe(struct platform_device *p)
{
	static const char * const name[] = { "multi-touch", "keyboard" };
	int i, ret;

	for (i = 0; i < 2; i++) {
		struct hid_device *h = hid_allocate_device();

		if (IS_ERR(h))
			return PTR_ERR(h);
		snprintf(h->name, sizeof(h->name), "Apple MTP %s", name[i]);
		snprintf(h->phys, sizeof(h->phys), "%s-%d (%s)", dev_name(&p->dev), i + 1, name[i]);
		h->ll_driver = &ll;
		h->bus = BUS_HOST;
		h->vendor = 0x05ac;
		h->product = 0x035a;
		h->version = 0x0510;
		h->type = i ? HID_TYPE_SPI_KEYBOARD : HID_TYPE_SPI_MOUSE;
		h->dev.parent = &p->dev;
		device_set_node(&h->dev, of_fwnode_handle(of_get_child_by_name(p->dev.of_node, name[i])));
		dev[i] = h;
		ret = hid_add_device(h);
		if (ret)
			return ret;
	}
	return misc_register(&misc);
}
static const struct of_device_id ids[] = { { .compatible = "eyelinux,fake-mtp" }, { } };
static struct platform_driver drv = {
	.probe = feed_probe,
	.driver = { .name = "fake-mtp", .of_match_table = ids, .suppress_bind_attrs = true },
};
builtin_platform_driver(drv);
MODULE_DESCRIPTION("made-up Apple trackpad for a test machine");
MODULE_LICENSE("GPL");
