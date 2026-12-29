/* mtdfake.c - lab-only stand-in for the phone's NAND, used by the B10-16 emulation.
 *
 * The Fanvil X210 updater (libota.so) talks to the flash through /dev/mtdN character
 * devices and ioctl(MEMGETINFO / MEMERASE / MEMGETBADBLOCK). A QEMU virt machine has no
 * NAND model, so this shim is LD_PRELOADed into the vendor httpd (and therefore into the
 * vendor CGI it forks): the partitions become ordinary files and the MTD ioctls are
 * emulated on top of them (lseek/pwrite64 syscalls only, no libc).
 *
 * build: clang --target=armv7-linux-gnueabi -nostdlib -shared -fPIC -fno-stack-protector \
 *            -fno-builtin -Wl,--hash-style=sysv -Wl,--build-id=none -o mtdfake.so mtdfake.c
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define SYS_write 4
#define SYS_lseek 19
#define SYS_ioctl 54
#define SYS_pwrite64 181
#define SYS_open 5

static long sys6(long n, long a, long b, long c, long d, long e, long f)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5) : "memory");
    return r0;
}

static unsigned slen(const char *s) { unsigned n = 0; while (s[n]) n++; return n; }

static void say(const char *s)
{
    long fd = sys6(SYS_open, (long)"/dev/console", 1 /*O_WRONLY*/, 0, 0, 0, 0);
    if (fd >= 0) { sys6(SYS_write, fd, (long)s, slen(s), 0, 0, 0); sys6(SYS_write, fd, (long)"\n", 1, 0, 0, 0); }
    sys6(SYS_write, 2, (long)s, slen(s), 0, 0, 0);
    sys6(SYS_write, 2, (long)"\n", 1, 0, 0, 0);
}

static void mem0(u8 *p, unsigned n) { while (n--) *p++ = 0; }

static u8 ff[131072];   /* one erased erase-block */

/* ---- diagnostic wrappers (libota file I/O on the fake partitions) ---- */
void *dlsym(void *handle, const char *symbol);
#define RTLD_NEXT ((void *)-1l)

static void sayx(const char *tag, unsigned long v)
{
    char b[40];
    unsigned i = 0, j;
    const char *hex = "0123456789abcdef";
    char tmp[16];
    while (tag[i] && i < 22) { b[i] = tag[i]; i++; }
    b[i++] = ' '; b[i++] = '0'; b[i++] = 'x';
    for (j = 0; j < 8; j++) tmp[j] = hex[(v >> (28 - 4 * j)) & 15];
    for (j = 0; j < 8; j++) b[i++] = tmp[j];
    b[i] = 0;
    say(b);
}

static void say2(const char *tag, const char *s)
{
    char b[200];
    unsigned i = 0;
    while (tag[i] && i < 40) { b[i] = tag[i]; i++; }
    b[i++] = ' ';
    while (*s && i < 198) b[i++] = *s++;
    b[i] = 0;
    say(b);
}

#define REAL(name, type) static type real_##name; if (!real_##name) real_##name = (type)dlsym(RTLD_NEXT, #name);

typedef void *(*fn_fopen)(const char *, const char *);
typedef unsigned (*fn_fread)(void *, unsigned, unsigned, void *);
typedef int (*fn_fseek)(void *, long, int);
typedef int (*fn_system)(const char *);
typedef long (*fn_pwrite)(int, const void *, unsigned, long, long, long, long, long);

void *fopen(const char *path, const char *mode)
{
    REAL(fopen, fn_fopen);
    void *r = real_fopen(path, mode);
    if (path[0] == '/' && path[1] == 'd' && path[5] == 'm')
        say2("[io] fopen", path);
    return r;
}

unsigned fread(void *p, unsigned sz, unsigned n, void *fp)
{
    REAL(fread, fn_fread);
    unsigned r = real_fread(p, sz, n, fp);
    if (r != n) { sayx("[io] fread short, want items", n); sayx("[io]   got", r); sayx("[io]   size", sz); }
    return r;
}

int fseek(void *fp, long off, int whence)
{
    REAL(fseek, fn_fseek);
    int r = real_fseek(fp, off, whence);
    if (r != 0) sayx("[io] fseek failed, offset", off);
    return r;
}

int system(const char *cmd)
{
    REAL(system, fn_system);
    say2("[io] system", cmd);
    return real_system(cmd);
}

long pwrite(int fd, const void *buf, unsigned n, long a, long b, long c, long d, long e)
{
    REAL(pwrite, fn_pwrite);
    long r = real_pwrite(fd, buf, n, a, b, c, d, e);
    if (r != n) sayx("[io] pwrite short, wanted", n);
    return r;
}

int ioctl(int fd, unsigned long request, ...)
{
    __builtin_va_list ap;
    void *arg;
    long r = 0;
    __builtin_va_start(ap, request);
    arg = __builtin_va_arg(ap, void *);
    __builtin_va_end(ap);

    switch (request) {
    case 0x80204d01: {            /* MEMGETINFO */
        u32 *m = arg;
        /* size of the backing file; the caller's stdio stream must not notice the probe */
        long cur = sys6(SYS_lseek, fd, 0, 1 /*SEEK_CUR*/, 0, 0, 0);
        long size = sys6(SYS_lseek, fd, 0, 2 /*SEEK_END*/, 0, 0, 0);
        if (cur >= 0) sys6(SYS_lseek, fd, cur, 0 /*SEEK_SET*/, 0, 0, 0);
        mem0((u8 *)m, 32);
        m[0] = 4;                 /* type = MTD_NAND */
        m[1] = 0;                 /* flags */
        m[2] = (u32)size;         /* size in bytes = size of the backing file */
        m[3] = 0x20000;           /* erasesize  = 128 KiB (same as the UBI image PEB) */
        m[4] = 0x800;             /* writesize  = 2048 (UBI min I/O of the image) */
        m[5] = 64;                /* erase blocks per unit 64 x 2048 = 128 KiB */
        m[6] = 64;                /* oobsize */
        say("[mtdfake] MEMGETINFO -> NAND, size from file, erasesize 0x20000, writesize 0x800");
        return 0;
    }
    case 0x40084d02: {            /* MEMERASE: struct erase_info_user { u32 start; u32 length; } */
        u32 *e = arg;
        unsigned i;
        if (ff[0] != 0xFF) { unsigned k; for (k = 0; k < sizeof ff; k++) ff[k] = 0xFF; }
        for (i = 0; i < e[1]; i += sizeof ff) {
            long off = e[0] + i;
            /* ARM EABI pwrite64(fd, buf, count, pad, off_lo, off_hi) = syscall 181 */
            r = sys6(SYS_pwrite64, fd, (long)ff, sizeof ff, 0, off & 0xFFFFFFFF, 0);
            if (r != sizeof ff) break;
        }
        say("[mtdfake] MEMERASE (set to 0xFF)");
        return r == sizeof ff ? 0 : -1;
    }
    case 0x40084d0b:              /* MEMGETBADBLOCK: loff_t offset */
        *(long long *)arg = 0;
        return 0;
    case 0x40084d0c:              /* MEMSETBADBLOCK: loff_t offset */
        say("[mtdfake] MEMSETBADBLOCK (ignored)");
        return 0;
    case 0xc00c4d04:              /* MEMREADOOB: struct mtd_oob_buf { u32 start; u32 length; u8 *ptr; } */
    case 0xc00c4d03: {            /* MEMWRITEOOB */
        u32 *o = arg;
        u8 *q = (u8 *)o[2];
        u32 n;
        if (request == 0xc00c4d04)
            for (n = 0; n < o[1] && n < 128; n++) q[n] = 0xFF;   /* clean (erased) OOB area */
        return 0;
    }
    default:
        return sys6(SYS_ioctl, fd, (long)request, (long)arg, 0, 0, 0);
    }
}
