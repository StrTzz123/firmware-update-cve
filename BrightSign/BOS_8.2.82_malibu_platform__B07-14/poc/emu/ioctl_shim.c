/* ioctl_shim.c -- guest-side LD_PRELOAD device shim for the qemu-user emulation of
 * BrightSign /usr/bin/check-for-update (CVE report B07-14).
 *
 * The vendor binary is executed UNMODIFIED.  Under qemu-user the NAND partitions
 * /dev/mtdN are plain files, so the MTD ioctls fail with ENOTTY and the updater
 * aborts long before it reaches the hash/signature stage.  This library is
 * preloaded into the guest process and makes those plain files behave like
 * healthy, read-only SLC NAND partitions (128 KiB erase blocks, 2 KiB pages + 64
 * byte OOB -- the geometry the updater itself asserts on):
 *   MEMGETINFO      -> an mtd_info_user whose size is the size of that file
 *   MEMGETBADBLOCK  -> 0 (block is good)
 * Every other ioctl, and every call that a real driver would have answered, is
 * passed through to libc untouched.  Nothing else is intercepted: hashing,
 * signature verification and the Secure-keys decision are all executed by the
 * vendor code itself.
 *
 * build (host cross toolchain, no guest libc needed):
 *   clang --target=aarch64-linux-gnu -fuse-ld=lld -nostdlib -shared -fPIC -O2 \
 *         -Wl,--hash-style=both -o ioctl_shim.so ioctl_shim.c
 * use:   qemu-aarch64 -L <rootfs> -E LD_PRELOAD=/tmp/ioctl_shim.so /usr/bin/check-for-update ...
 */
typedef unsigned char u8;
typedef unsigned int u32;
typedef unsigned long u64;
typedef long i64;

#define MEMGETINFO     0x80204d01
#define MEMGETBADBLOCK 0x40084d0b
#define MTD_NANDFLASH  4
#define MTD_WRITEABLE  0x400
#define ENOTTY         25
#define RTLD_NEXT      ((void *)-1L)
#define SYS_fstat      80                  /* aarch64 */

struct mtd_info_user {              /* linux/mtd/mtd-abi.h */
    u8  type;
    u32 flags;
    u32 size;
    u32 erasesize;
    u32 writesize;
    u32 oobsize;
    u64 padding;
};

extern void *dlsym(void *handle, const char *name);
extern int  *__errno_location(void);

static long raw_fstat_size(int fd)
{
    u64 st[26];                    /* struct stat, aarch64: st_size is at byte 48 */
    register long x8 __asm__("x8") = SYS_fstat;
    register long x0 __asm__("x0") = fd;
    register long x1 __asm__("x1") = (long)st;
    __asm__ volatile("svc #0" : "+r"(x0) : "r"(x8), "r"(x1) : "memory", "cc");
    return x0 == 0 ? (long)st[6] : -1L;
}

__attribute__((visibility("default")))
long ioctl(int fd, unsigned long cmd, void *arg)
{
    static long (*real_ioctl)(int, unsigned long, void *);
    if (!real_ioctl)
        real_ioctl = (long (*)(int, unsigned long, void *))dlsym(RTLD_NEXT, "ioctl");
    long r = real_ioctl(fd, cmd, arg);              /* sets errno like the real call */
    u32 request = (u32)cmd;                         /* the kernel only looks at 32 bits of cmd */
    if (r == 0 || (request != MEMGETINFO && request != MEMGETBADBLOCK))
        return r;
    if (*__errno_location() != ENOTTY)
        return r;                                   /* a real driver answered: keep its error */
    if (request == MEMGETBADBLOCK)
        return 0;                                   /* no bad blocks in the synthetic NAND */
    long size = raw_fstat_size(fd);
    if (size <= 0)
        return r;
    struct mtd_info_user mi;
    mi.type = MTD_NANDFLASH;
    mi.flags = MTD_WRITEABLE;
    mi.size = (u32)size;
    mi.erasesize = 0x20000;                         /* synthetic geometry: 128 KiB blocks */
    mi.writesize = 2048;                            /*                        2 KiB pages   */
    mi.oobsize = 64;                                /*                        64 B spare area */
    mi.padding = 0;
    __builtin_memcpy(arg, &mi, sizeof mi);
    return 0;
}
