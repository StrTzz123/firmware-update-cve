/* Lab shim for running the vendor binaries under a Debian glibc loader
 * Build (host clang, no cross sysroot needed):
 *   clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -c labshim.c -o labshim.o
 *   ld.lld -m armelf_linux_eabi -shared -o labshim.so labshim.o libc.so.6          # popen()/system() logger (qemu-user runs)
 *   ... same with -DLAB_NO_SHELL ...                                                # flash0 only (full-system guest)
 * (the firmware ships no libc: /lib is an empty directory in the app partition).
 * It implements NO firmware logic.  It only
 *   - logs popen() command strings instead of forking a host shell, and
 *   - (optional, FLASH0_TOTAL env set) fakes the two board-flash ioctl replies
 *     that spk expects from /dev/flash0 at start-up.
 * Freestanding: no libc headers are available for the cross target. */
typedef __builtin_va_list va_list;
typedef unsigned long ulong;
typedef unsigned int uint;
extern void *stderr;
extern int openat(int, const char *, int, ...);
extern int fcntl(int, int, ...);
extern int syscall(long, ...);
extern void *fopen(const char *, const char *);
extern int fclose(void *);
extern int fprintf(void *, const char *, ...);
extern char *getenv(const char *);
extern ulong strtoul(const char *, char **, int);
extern int strcmp(const char *, const char *);

#define O_CREAT 0x40
#define F_SETFD 2
#define FD_CLOEXEC 1
#define AT_FDCWD (-100)

#ifndef LAB_NO_SHELL
void *popen(const char *cmd, const char *mode)
{
    fprintf(stderr, "[lab-shim] popen(\"%s\") intercepted, not executed\n", cmd ? cmd : "(null)");
    return fopen("/dev/null", (mode && *mode == 'w') ? "w" : "r");
}

int pclose(void *f) { return f ? fclose(f) : -1; }

int system(const char *cmd)
{
    fprintf(stderr, "[lab-shim] system(\"%s\") intercepted, not executed\n", cmd ? cmd : "(null)");
    return 0;
}
#endif

static int flash_fd = -1;
static uint total, avail;

static int fake_flash(void)
{
    if (flash_fd < 0) {
        const char *t = getenv("FLASH0_TOTAL"), *a = getenv("FLASH0_AVAIL");
        total = t ? (uint)strtoul(t, 0, 0) : 0;
        avail = a ? (uint)strtoul(a, 0, 0) : 0;
        flash_fd = openat(AT_FDCWD, "/dev/null", 2);
        if (flash_fd >= 0) fcntl(flash_fd, F_SETFD, FD_CLOEXEC);
        fprintf(stderr, "[lab-shim] open(\"/dev/flash0\") -> fake fd %d (FLASH0_TOTAL=%u FLASH0_AVAIL=%u)\n", flash_fd, total, avail);
    }
    return flash_fd;
}

int open(const char *path, int flags, ...)
{
    va_list ap; int mode = 0;
    if (flags & O_CREAT) { __builtin_va_start(ap, flags); mode = __builtin_va_arg(ap, int); __builtin_va_end(ap); }
    if (path && !strcmp(path, "/dev/flash0")) return fake_flash();
    return openat(AT_FDCWD, path, flags, mode);
}

int openat(int dirfd, const char *path, int flags, ...)
{
    va_list ap; int mode = 0;
    if (flags & O_CREAT) { __builtin_va_start(ap, flags); mode = __builtin_va_arg(ap, int); __builtin_va_end(ap); }
    if (dirfd == AT_FDCWD && path && !strcmp(path, "/dev/flash0")) return fake_flash();
    return syscall(322 /*__NR_openat*/, dirfd, path, flags, mode);
}

int ioctl(int fd, ulong req, ...)
{
    va_list ap; void *arg; uint v = 0;
    __builtin_va_start(ap, req); arg = __builtin_va_arg(ap, void *); __builtin_va_end(ap);
    if (flash_fd >= 0 && fd == flash_fd) {
        if (req == 0x80044600u) { if (arg) *(uint *)arg = total; v = total; }
        else if (req == 0x80044601u) {
            /* spk (0xa2aa4) compares the 32 bytes written here with its own
                   sha256(u64le total || "QeYjRmXjFhewoiur" || "dldvjaldkrjlqwdw") (see FLASH0_TOKEN) */
            static unsigned char tok[32]; static int tok_ok;
            if (!tok_ok) {
                const char *h = getenv("FLASH0_TOKEN"); int i;
                tok_ok = 1;
                if (h) for (i = 0; i < 32 && h[2 * i] && h[2 * i + 1]; i++) {
                    unsigned x; char b[3] = {h[2 * i], h[2 * i + 1], 0};
                    x = (uint)strtoul(b, 0, 16); tok[i] = (unsigned char)x; }
                if (arg) { char *d = (char *)arg; for (i = 0; i < 32; i++) d[i] = tok[i]; }
            }
            v = 32;
        }
        fprintf(stderr, "[lab-shim] ioctl(fake flash0 fd, 0x%08lx) -> %u bytes\n", req, v);
        return 0;
    }
    return syscall(54 /*__NR_ioctl*/, fd, req, arg);
}
