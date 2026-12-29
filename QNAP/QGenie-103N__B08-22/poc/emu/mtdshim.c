/* mtdshim.c - flash (MTD) back-end for the QEMU emulation of the QNAP QGenie-103N (B08-22 PoC).
 *
 * The emulator kernel has no flash driver, so the vendor update chain would stop at "Could not open mtd device".
 * This library is loaded with LD_PRELOAD next to the UNMODIFIED vendor binaries (MIPS32 LE, uClibc 0.9.29) and
 * gives them the two files the vendor tools need to reach the flash - nothing else is changed:
 *
 *   open("/proc/mtd")        -> /lab/proc_mtd          partition table of the device (name -> mtdN)
 *   open("/dev/mtdN")        -> /lab/mtd/mtdN          the partition as a plain file (the "flash")
 *   open("/proc/modules")    -> /lab/proc_modules      empty: the vendor kernel has its drivers built in; the emulator
 *                                                       kernel has two modules for the emulated NIC, and the vendor
 *                                                       /sbin/stop_services.sh (run before flashing) would rmmod them
 *   ioctl(fd, MEMGETINFO)    -> type/size/erasesize of the file, success
 *   ioctl(fd, MEMUNLOCK)     -> success (no-op)
 *   ioctl(fd, MEMERASE)      -> fills [start, start+length) with 0xFF like a NOR flash, success
 *   reboot()                 -> logged to the console and swallowed so that the VM survives the vendor reboot and the
 *                               evidence can be collected
 *
 * It contains no knowledge of httpd/upgraded/ezpup/mtd logic: header, CRC, product and platform checks are all made by
 * the vendor /sbin/mtd itself.  Raw Linux o32 syscalls only (no libc code is called for the redirected paths).
 * Every redirected open, every ioctl on a flash fd and the number of bytes written to the flash are logged to
 * /dev/console with the pid of the calling process.
 *
 * build: clang --target=mipsel-linux-gnu -march=mips32 -mabi=32 -EL -nostdlib -fno-builtin -fno-stack-protector
 *          -fPIC -shared -fuse-ld=lld -Wl,-soname,mtdshim.so -Wl,-z,noseparate-code -Wl,--no-rosegment -Wl,-z,norelro
 *          -Wl,-z,max-page-size=65536 -Wl,-z,common-page-size=4096 -Wl,--build-id=none -o mtdshim.so mtdshim.c
 */

typedef unsigned char u8;
typedef unsigned int u32;

#define NULL ((void *)0)

#define O_RDONLY 0x000
#define O_WRONLY 0x001
#define O_RDWR 0x002
#define O_APPEND 0x008
#define O_CREAT 0x100
#define O_TRUNC 0x0200
#define O_EXCL 0x400
#define SEEK_SET 0
#define SEEK_CUR 1
#define SEEK_END 2

#define MEMGETINFO 0x40204d01
#define MEMERASE 0x80084d02
#define MEMUNLOCK 0x80084d06
#define ERASESIZE 0x10000
#define MAXFD 1024

/* ---------------------------------------------------------------- raw Linux o32 syscalls */
static long sc(long nr, long a, long b, long c)
{
    register long v0 asm("$2") = nr;
    register long a0 asm("$4") = a;
    register long a1 asm("$5") = b;
    register long a2 asm("$6") = c;
    register long a3 asm("$7") = 0;
    __asm__ __volatile__("syscall"
                         : "+r"(v0), "+r"(a3), "+r"(a0), "+r"(a1), "+r"(a2)
                         :
                         : "memory", "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25",
                           "hi", "lo");
    if (a3) return -v0;
    return v0;
}
static long sys_read(int fd, void *buf, u32 n) { return sc(4003, fd, (long)buf, n); }
static long sys_write(int fd, const void *buf, u32 n) { return sc(4004, fd, (long)buf, n); }
static long sys_open(const char *p, int flags, int mode) { return sc(4005, (long)p, flags, mode); }
static long sys_close(int fd) { return sc(4006, fd, 0, 0); }
static long sys_lseek(int fd, long off, int whence) { return sc(4019, fd, off, whence); }
static long sys_ioctl(int fd, u32 cmd, void *arg) { return sc(4054, fd, cmd, (long)arg); }
static long sys_getpid(void) { return sc(4020, 0, 0, 0); }

extern int *__errno_location(void);
static long ret(long r)                  /* syscall result -> C convention (errno set on failure) */
{
    if (r < 0) *__errno_location() = (int)-r;
    return r;
}

/* ---------------------------------------------------------------- tiny helpers */
static u32 slen(const char *s) { u32 n = 0; while (s[n]) n++; return n; }
static int eq(const char *a, const char *b)
{
    u32 i = 0;
    while (a[i] && a[i] == b[i]) i++;
    return a[i] == b[i];
}
static const char *mtdname_of(const char *p)        /* "/dev/mtdN" -> "mtdN", else NULL */
{
    u32 i;
    if (p[0] != '/' || p[1] != 'd' || p[2] != 'e' || p[3] != 'v' || p[4] != '/' || p[5] != 'm' || p[6] != 't' || p[7] != 'd') return 0;
    for (i = 8; p[i] >= '0' && p[i] <= '9'; i++) {}
    if (i == 8 || p[i] != 0 || i > 10) return 0;
    return p + 5;
}

static void klog(const char *s)
{
    static const char con[] = "/dev/console";
    long fd = sys_open(con, O_WRONLY, 0);
    if (fd >= 0) {
        sys_write(fd, s, slen(s));
        sys_close(fd);
    }
}
static void kdec(u32 v)
{
    char b[12];
    int i = 12;
    b[11] = 0;
    if (!v) { klog("0"); return; }
    while (v && i > 1) { b[--i] = (u8)('0' + v % 10); v /= 10; }
    klog(b + i);
}
static void khex(u32 v)
{
    char b[9];
    int t;
    for (t = 0; t < 8; t++) b[t] = "0123456789abcdef"[(v >> (28 - 4 * t)) & 15];
    b[8] = 0;
    klog(b);
}
static void kpid(void) { klog("[mtdshim pid "); kdec(sys_getpid()); klog("] "); }

/* ---------------------------------------------------------------- interposed entry points */
static u8 g_mtd[MAXFD];                 /* fd is a redirected flash device */
static char g_name[MAXFD][5];           /* "mtdN"  */
static u32 g_wbytes[MAXFD], g_wcalls[MAXFD];

int open(const char *path, int flags, int mode);
void *fopen(const char *path, const char *mode);
int ioctl(int fd, unsigned long cmd, u8 *arg);
long write(int fd, const void *buf, unsigned long count);
int close(int fd);
int reboot(int cmd);

static long open_common(const char *path, int flags, int mode)
{
    static const char ptab[] = "/proc/mtd", pmod[] = "/proc/modules";
    char npath[24];
    const char *mn;
    long fd;
    u32 i;
    if (eq(path, ptab)) path = "/lab/proc_mtd";
    else if (eq(path, pmod)) path = "/lab/proc_modules";
    mn = mtdname_of(path);
    if (mn) {
        for (i = 0; i < 5; i++) npath[i] = "/lab/mtd/"[i];
        for (i = 0; i < 4; i++) npath[9 + i] = mn[i];
        npath[9 + 4] = 0;
        path = npath;
    }
    fd = sys_open(path, flags, mode);
    if (fd >= 0 && fd < MAXFD) {
        g_mtd[fd] = 0;
        if (mn) {
            g_mtd[fd] = 1;
            for (i = 0; i < 4; i++) g_name[fd][i] = mn[i];
            g_name[fd][4] = 0;
            g_wbytes[fd] = 0;
            g_wcalls[fd] = 0;
            kpid(); klog("open(/dev/");
        }
    }
    return fd;
}

int open(const char *path, int flags, int mode) { return (int)ret(open_common(path, flags, mode)); }

void *fopen(const char *path, const char *mode)
{
    int flags, fd;
    char plus = 0;
    extern void *fdopen(int fd, const char *mode);
    if (mode[0] != 'r' && mode[0] != 'w' && mode[0] != 'a') return 0;
    if (mode[1] == '+' || (mode[1] && mode[2] == '+')) plus = 1;
    flags = mode[0] == 'r' ? (plus ? O_RDWR : O_RDONLY) : mode[0] == 'w' ? (plus ? O_RDWR : O_WRONLY) | O_CREAT | O_TRUNC
                                                                        : (plus ? O_RDWR : O_WRONLY) | O_CREAT | O_APPEND;
    fd = (int)ret(open_common(path, flags, 0666));
    if (fd < 0) return 0;
    return fdopen(fd, mode);
}

int ioctl(int fd, unsigned long cmd, u8 *arg)
{
    static u8 ff[4096];
    static int ff_ready;
    long r, pos, end;
    u32 start = 0, length = 0, t;
    if (fd < 0 || fd >= MAXFD || !g_mtd[fd]) return (int)ret(sys_ioctl(fd, (u32)cmd, arg));
    if (cmd == MEMGETINFO) {
        pos = sys_lseek(fd, 0, SEEK_CUR);
        end = sys_lseek(fd, 0, SEEK_END);
        sys_lseek(fd, pos, SEEK_SET);
        for (t = 0; t < 32; t++) arg[t] = 0;
        *(u32 *)(arg + 0) = 3;                 /* type   MTD_NORFLASH */
        *(u32 *)(arg + 4) = 0;                 /* flags  */
        *(u32 *)(arg + 8) = (u32)end;          /* size   */
        *(u32 *)(arg + 12) = ERASESIZE;        /* erasesize */
        *(u32 *)(arg + 16) = 1;                /* writesize */
        kpid(); klog("MEMGETINFO("); klog(g_name[fd]); klog("): size "); kdec((u32)end); klog(" erasesize 65536\n");
        return 0;
    }
    if (cmd == MEMUNLOCK) return 0;
    if (cmd == MEMERASE) {
        start = *(u32 *)(arg + 0);
        length = *(u32 *)(arg + 4);
        if (!ff_ready) { for (t = 0; t < sizeof ff; t++) ff[t] = 0xFF; ff_ready = 1; }
        sys_lseek(fd, start, SEEK_SET);
        while (length) {
            u32 n = length > sizeof ff ? sizeof ff : length;
            r = sys_write(fd, ff, n);
            if (r <= 0) break;
            length -= (u32)r;
        }
        kpid(); klog("MEMERASE("); klog(g_name[fd]); klog("): start 0x"); khex(start); klog(" length 0x"); khex(*(u32 *)(arg + 4)); klog(" -> erased to 0xFF\n");
        return 0;
    }
    r = sys_ioctl(fd, (u32)cmd, arg);
    kpid(); klog("ioctl("); klog(g_name[fd]); klog(", 0x"); khex((u32)cmd); klog(") passed to the kernel\n");
    return (int)ret(r);
}

long write(int fd, const void *buf, unsigned long count)
{
    long r;
    if (fd < 0 || fd >= MAXFD || !g_mtd[fd]) return ret(sys_write(fd, buf, (u32)count));
    r = sys_write(fd, buf, (u32)count);
    if (r > 0) { g_wbytes[fd] += (u32)r; g_wcalls[fd]++; }
    return ret(r);
}

int close(int fd)
{
    if (fd >= 0 && fd < MAXFD && g_mtd[fd]) {
        kpid(); klog("close("); klog(g_name[fd]); klog("): "); kdec(g_wcalls[fd]); klog(" write() calls, ");
        kdec(g_wbytes[fd]); klog(" bytes written to the flash partition\n");
        g_mtd[fd] = 0;
    }
    return (int)ret(sys_close(fd));
}

int reboot(int cmd)
{
    kpid(); klog("reboot("); kdec((u32)cmd); klog(") - intercepted by the emulator (VM keeps running)\n");
    return 0;
}
