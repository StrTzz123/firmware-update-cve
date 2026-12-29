// SPDX-License-Identifier: GPL-2.0
/* QEMU lab only. Advertise the firmware family and accept an open on 241:*.
 * No flash, PDU physics or proprietary commands are implemented. */
#include <linux/init.h>
#include <linux/fs.h>
#include <linux/sysctl.h>
#include <linux/printk.h>
#include <linux/errno.h>
static char lab_board[] = "kira";
static char lab_product[] = "pdu";
static char lab_production[] = "0";
#define LAB_ENTRY(n,b) { .procname = n, .data = b, .maxlen = sizeof(b), .mode = 0444, .proc_handler = proc_dostring }
static struct ctl_table lab_info[] = {
    LAB_ENTRY("boardtype",lab_board),
    LAB_ENTRY("producttype",lab_product),
    LAB_ENTRY("production",lab_production),
    {}
};
static long lab_request(struct file *file, unsigned int req, unsigned long arg)
{
    pr_info_ratelimited("lab: eric%u unsupported ioctl 0x%x\n", iminor(file_inode(file)), req);
    return -ENOTTY;
}
static const struct file_operations lab_ops = { .unlocked_ioctl = lab_request };
static int __init lab_start(void)
{
    int rc = register_chrdev(241, "lab_eric", &lab_ops);
    pr_info("lab: 241 registration rc=%d, board=kira product=pdu production=0 (simulation)\n",rc);
    if (!register_sysctl("kernel", lab_info)) return -ENOMEM;
    return rc;
}
late_initcall(lab_start);
