// SPDX-License-Identifier: GPL-2.0
/*
 * rc74xa_ec: read and write RC74XA EC RAM (0x800000-0x80ffff) through the EC's own
 * port 0x66 commands 0x92 (read: addr hi, addr lo -> byte) and 0x93 (write:
 * addr hi, addr lo, byte), using the kernel EC driver's locked ec_transaction()
 * so no other EC traffic can interleave.
 *
 * echo "r 0x1021" > /proc/rc74xa_ec ; cat /proc/rc74xa_ec
 * echo "w 0x0175 0x28" > /proc/rc74xa_ec
 * echo cycle > /proc/rc74xa_ec       power-cycle the controller, queue only "gamepad off"
 * echo cycleflood > /proc/rc74xa_ec  power-cycle it and keep "enter loader" queued for 1.5 s
 */
#include <linux/acpi.h>
#include <linux/delay.h>
#include <linux/module.h>
#include <linux/proc_fs.h>
#include <linux/uaccess.h>

#define EC_CMD_RAM_READ  0x92
#define EC_CMD_RAM_WRITE 0x93

/* EC RAM offsets (0x800000 base) and port 0x66 commands used by the controller power cycle */
#define EC_CMD_STANDBY_ENTER	0x98	/* sets 0x8003a0 bit 1 so 0x86 powers the controller back on */
#define EC_CMD_STANDBY_EXIT	0x86	/* cuts controller power when the countdown is pending */
#define EC_OFF_COUNTDOWN	0x0175
#define EC_QUEUE_RING		0x1010
#define EC_QUEUE_READ		0x101d
#define EC_QUEUE_WRITE		0x1020
#define EC_REQ_GAMEPAD_OFF	0xc0	/* controller I2C cmd 16 data 0 */

static char last_result[128] = "none\n";

static int ec_ram_read(unsigned int addr, u8 *val)
{
	u8 wdata[2] = { addr >> 8, addr & 0xff };

	return ec_transaction(EC_CMD_RAM_READ, wdata, 2, val, 1);
}

static int ec_ram_write(unsigned int addr, u8 val)
{
	u8 wdata[3] = { addr >> 8, addr & 0xff, val };

	return ec_transaction(EC_CMD_RAM_WRITE, wdata, 3, NULL, 0);
}

/*
 * Power-cycle the controller through the EC's own 0x98/0x86 handlers and
 * replace every message the 0x86 handler queues with "gamepad processing off".
 * The EC finishes a port 0x66 command before reading the next one, so the
 * ring is rewritten before its queue task can send anything.
 */
static int controller_cycle(void)
{
	u8 rd, wr, i;
	int ret;

	ret = ec_transaction(EC_CMD_STANDBY_ENTER, NULL, 0, NULL, 0);
	if (!ret)
		ret = ec_ram_write(EC_OFF_COUNTDOWN, 0x28);
	if (!ret)
		ret = ec_transaction(EC_CMD_STANDBY_EXIT, NULL, 0, NULL, 0);
	if (!ret)
		ret = ec_ram_read(EC_QUEUE_READ, &rd);
	if (!ret)
		ret = ec_ram_read(EC_QUEUE_WRITE, &wr);
	if (ret)
		return ret;
	if (rd > 12 || wr > 12)
		return -EIO;
	for (i = rd; i != wr && !ret; i = (i + 1) % 13)
		ret = ec_ram_write(EC_QUEUE_RING + i, EC_REQ_GAMEPAD_OFF);
	scnprintf(last_result, sizeof(last_result), "cycle rd=%u wr=%u ret=%d\n", rd, wr, ret);
	return ret;
}

#define EC_CTRL_FLAGS		0x030a	/* bit 5: controller ready, gates every send */
#define EC_CTRL_READY		0x20
#define EC_REQ_ENTER_LOADER	0xc1	/* controller I2C cmd 15 */
#define FLOOD_MS		1500
#define FLOOD_STEP_MS		5

/*
 * Keep the ring full of "gamepad off" then "enter loader" and the ready bit set
 * while the controller boots, so the EC sends as soon as the controller's I2C
 * slave acknowledges instead of waiting for its readiness reply.
 */
static int controller_flood(void)
{
	unsigned int elapsed, sends = 0;
	u8 rd, flags, i, first = 1;
	int ret;

	for (elapsed = 0; elapsed < FLOOD_MS; elapsed += FLOOD_STEP_MS) {
		ret = ec_ram_read(EC_QUEUE_READ, &rd);
		if (!ret)
			ret = ec_ram_read(EC_CTRL_FLAGS, &flags);
		if (ret)
			return ret;
		if (rd > 12)
			return -EIO;
		for (i = 0; i < 12 && !ret; i++)
			ret = ec_ram_write(EC_QUEUE_RING + (rd + i) % 13,
					   first && i == 0 ? EC_REQ_GAMEPAD_OFF : EC_REQ_ENTER_LOADER);
		if (!ret)
			ret = ec_ram_write(EC_QUEUE_WRITE, (rd + 12) % 13);
		if (!ret && !(flags & EC_CTRL_READY))
			ret = ec_ram_write(EC_CTRL_FLAGS, flags | EC_CTRL_READY);
		if (ret)
			return ret;
		first = 0;
		sends++;
		msleep(FLOOD_STEP_MS);
	}
	scnprintf(last_result, sizeof(last_result), "flood refills=%u\n", sends);
	return 0;
}

static ssize_t rc74xa_ec_write(struct file *file, const char __user *ubuf,
			   size_t len, loff_t *off)
{
	char line[32];
	unsigned int addr, val;
	u8 rdata;
	int ret;

	if (len >= sizeof(line))
		return -EINVAL;
	if (copy_from_user(line, ubuf, len))
		return -EFAULT;
	line[len] = '\0';

	if (sscanf(line, "r %x", &addr) == 1 && addr <= 0xffff) {
		ret = ec_ram_read(addr, &rdata);
		if (ret)
			return ret;
		scnprintf(last_result, sizeof(last_result), "0x80%04x 0x%02x\n", addr, rdata);
		return len;
	}
	if (sscanf(line, "w %x %x", &addr, &val) == 2 && addr <= 0xffff && val <= 0xff) {
		ret = ec_ram_write(addr, val);
		if (ret)
			return ret;
		scnprintf(last_result, sizeof(last_result), "0x80%04x <- 0x%02x\n", addr, val);
		return len;
	}
	if (!strncmp(line, "cycleflood", 10)) {
		ret = controller_cycle();
		if (!ret)
			ret = controller_flood();
		return ret ? ret : len;
	}
	if (!strncmp(line, "cycle", 5)) {
		ret = controller_cycle();
		return ret ? ret : len;
	}
	return -EINVAL;
}

static ssize_t rc74xa_ec_read(struct file *file, char __user *ubuf, size_t len, loff_t *off)
{
	return simple_read_from_buffer(ubuf, len, off, last_result, strlen(last_result));
}

static const struct proc_ops rc74xa_ec_ops = {
	.proc_read = rc74xa_ec_read,
	.proc_write = rc74xa_ec_write,
};

static int __init rc74xa_ec_init(void)
{
	return proc_create("rc74xa_ec", 0600, NULL, &rc74xa_ec_ops) ? 0 : -ENOMEM;
}

static void __exit rc74xa_ec_exit(void)
{
	remove_proc_entry("rc74xa_ec", NULL);
}

module_init(rc74xa_ec_init);
module_exit(rc74xa_ec_exit);
MODULE_LICENSE("GPL");
