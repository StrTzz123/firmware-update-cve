// SPDX-License-Identifier: GPL-2.0
// Volatile configuration partition for an isolated arm64 QEMU guest only.
// This implements plain byte storage. It has no backing device, ECC or OOB.
#include <linux/module.h>
#include <linux/mtd/mtd.h>
#include <linux/vmalloc.h>
#include <linux/sizes.h>
static u8 *buf;
static int cfg_read(struct mtd_info *m, loff_t off, size_t len, size_t *done, u8 *dst)
{
    if (off < 0 || off > m->size || len > m->size-off) return -EINVAL;
    memcpy(dst,buf+off,len);
    *done = len;
    return 0;
}
static int cfg_write(struct mtd_info *m, loff_t off, size_t len, size_t *done, const u8 *src)
{
    if (off < 0 || off > m->size || len > m->size-off) return -EINVAL;
    memcpy(buf+off,src,len);
    *done = len;
    return 0;
}
static int cfg_erase(struct mtd_info *m, struct erase_info *op)
{
    if (op->addr > m->size || op->len > m->size-op->addr) return -EINVAL;
    memset(buf+op->addr,0xff,op->len);
    return 0;
}
static int cfg_good(struct mtd_info *m, loff_t off) { return 0; }
static struct mtd_info store = {
    .name = "config", .owner = THIS_MODULE, .type = MTD_NANDFLASH,
    .flags = MTD_CAP_NANDFLASH, .size = SZ_2M, .erasesize = SZ_128K,
    .writesize = SZ_2K, .writebufsize = SZ_2K,
    ._read = cfg_read, ._write = cfg_write, ._erase = cfg_erase, ._block_isbad = cfg_good,
};
static int __init cfg_init(void)
{
    int rc;
    buf = vmalloc(store.size);
    if (!buf) return -ENOMEM;
    memset(buf,0xff,store.size);
    rc = mtd_device_register(&store,NULL,0);
    if (rc) vfree(buf);
    else pr_info("B10-20: RAM-only 2 MiB config partition ready\n");
    return rc;
}
static void __exit cfg_exit(void)
{
    mtd_device_unregister(&store);
    vfree(buf);
}
module_init(cfg_init);
module_exit(cfg_exit);
MODULE_LICENSE("GPL");
MODULE_DESCRIPTION("RAM-only configuration MTD for a QEMU boot test");
