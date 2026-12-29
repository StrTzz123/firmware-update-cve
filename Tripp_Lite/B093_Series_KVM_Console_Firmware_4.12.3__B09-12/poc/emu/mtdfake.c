/*
 * mtdfake.c - MTD fake library (ARMv7 hard-float, freestanding) for the emulation lab.
 *
 * The vendor /bin/netflash refuses to do anything until it has opened its flash
 * region (default /dev/flash/image) and issued ioctl(MEMGETINFO).  The qemu-user
 * jail has no MTD device, so this shim:
 *   - redirects open()/stat() of "/dev/flash/..." to a regular backing file (BACKING);
 *   - answers ioctl(MEMGETINFO) for that fd with a 32 MiB NOR geometry;
 *   - logs every other MTD ioctl it sees and returns -EOPNOTSUPP (nothing is
 *     ever erased or locked; in "-t" mode netflash never asks).
 * Every other call is passed to the kernel unchanged.  All other paths given to
 * open() are opened with the raw openat() syscall, so the shim needs no libc.
 *
 * Loaded through a scratch copy of netflash whose DT_NEEDED string "libdl.so.0" is replaced by
 * "/mnt/mf.so" (patch_netflash_jail.py): this uClibc build ignores LD_PRELOAD for PLT binding and
 * only reads SYSV .hash tables.  Build:
 *   clang -target armv7-linux-gnueabihf -nostdlib -shared -fPIC -fuse-ld=lld -Wl,--hash-style=sysv \
 *         -Wl,--no-as-needed -o mf.so mtdfake.c <rootfs>/lib/libdl.so.0
 */
typedef unsigned int u32;
typedef unsigned long long u64;

#define BACKING     "/mnt/fakeflash.bin"
#define FLASH_PREFIX "/dev/flash/"
#define AT_FDCWD    -100
#define O_CREAT      0100
#define EOPNOTSUPP   95

#define MEMGETINFO   0x80204d01UL  /* _IOW('M', 1, 32 bytes): the value netflash passes */
#define MEMERASE     0x40084d02UL
#define MEMWRITE     0x80384d08UL
#define MEMREAD      0x80384d09UL
#define MEMLOCK      0x40084d05UL
#define MEMUNLOCK    0x40084d06UL
#define MEMGETOOBSEL 0x80c84d0aUL
#define MEMGETBADBLOCK 0x40084d0bUL
#define MEMSETBADBLOCK 0x40084d0cUL
#define OTPSELECT    0x80044d0dUL
#define ECCGETLAYOUT 0x81484d01UL

static long sys3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

static long sys4(long n, long a, long b, long c, long d)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2), "r"(r3) : "memory");
    return r0;
}

static unsigned slen(const char *s)
{
    unsigned n = 0;
    while (s[n]) n++;
    return n;
}

static int seq(const char *a, const char *b)
{
    unsigned i;
    for (i = 0;; i++) {
        if (a[i] != b[i]) return 0;
        if (!a[i]) return 1;
    }
}

static int starts(const char *s, const char *p)
{
    unsigned i;
    for (i = 0; p[i]; i++)
        if (s[i] != p[i]) return 0;
    return 1;
}

static void puts2(const char *s)
{
    sys3(4, 2, (long)s, slen(s));
}

static void puthex2(u64 v)
{
    char b[19];
    int i;
    b[0] = '0'; b[1] = 'x';
    for (i = 0; i < 16; i++) {
        int d = (v >> (60 - 4 * i)) & 0xf;
        b[2 + i] = d < 10 ? '0' + d : 'a' + d - 10;
    }
    b[18] = 0;
    puts2(b);
}

static unsigned char fake[256];

int open(const char *path, int flags, ...)
{
    __builtin_va_list ap;
    int mode = 0;
    const char *real = path;
    __builtin_va_start(ap, flags);
    if (flags & O_CREAT) mode = __builtin_va_arg(ap, int);
    __builtin_va_end(ap);
    if (path && starts(path, FLASH_PREFIX)) {
        real = BACKING;
        puts2("mtdfake: open(");
        puts2(path);
        puts2(") -> ");
        puts2(BACKING);
        puts2("\n");
    }
    int fd = (int)sys4(322, AT_FDCWD, (long)real, flags, mode);
    if (fd >= 0 && fd < 256 && real != path) fake[fd] = 1;
    return fd;
}

int open64(const char *path, int flags, ...)
{
    __builtin_va_list ap;
    int mode = 0;
    const char *real = path;
    __builtin_va_start(ap, flags);
    if (flags & O_CREAT) mode = __builtin_va_arg(ap, int);
    __builtin_va_end(ap);
    if (path && starts(path, FLASH_PREFIX)) real = BACKING;
    int fd = (int)sys4(322, AT_FDCWD, (long)real, flags, mode);
    if (fd >= 0 && fd < 256 && real != path) fake[fd] = 1;
    return fd;
}

int ioctl(int fd, unsigned long req, void *arg)
{
    if (fd >= 0 && fd < 256 && fake[fd]) {
        if (req == MEMGETINFO) {
            /* struct mtd_info_user: type, flags, size, erasesize, writesize, oobsize, padding */
            u32 *w = (u32 *)arg;
            ((unsigned char *)arg)[0] = 3;      /* MTD_NORFLASH */
            w[1] = 0x800;                       /* MTD_WRITEABLE */
            w[2] = 32u * 1024 * 1024;           /* size */
            w[3] = 0x10000;                     /* erasesize 64 KiB */
            w[4] = 1;                           /* writesize */
            w[5] = 0;                           /* oobsize */
            *(u64 *)(w + 6) = 0;
            puts2("mtdfake: ioctl(MEMGETINFO) -> NOR 32MiB erasesize=64K\n");
            return 0;
        }
        puts2("mtdfake: ioctl(req=");
        puthex2((u64)req);
        puts2(") on fake flash -> -EOPNOTSUPP\n");
        return -EOPNOTSUPP;
    }
    return (int)sys3(54, fd, (long)req, (long)arg);
}

int close(int fd)
{
    if (fd >= 0 && fd < 256) fake[fd] = 0;
    return (int)sys3(6, fd, 0, 0);
}

/* stat()/stat64()/lstat(): raw stat64 / lstat64 syscalls on the backing file. */
static int stat_common(long nr, const char *path, void *buf)
{
    const char *real = path;
    if (path && starts(path, FLASH_PREFIX)) real = BACKING;
    return (int)sys3(nr, (long)real, (long)buf, 0);
}

int stat(const char *path, void *buf) { return stat_common(196, path, buf); }
int stat64(const char *path, void *buf) { return stat_common(196, path, buf); }
int lstat(const char *path, void *buf) { return stat_common(197, path, buf); }
int lstat64(const char *path, void *buf) { return stat_common(197, path, buf); }
