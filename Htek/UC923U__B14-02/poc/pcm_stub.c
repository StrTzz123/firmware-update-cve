/* pcm_stub.c -- freestanding MIPS32r2 o32 LD_PRELOAD shim for the Htek UC923U emulation.
 *
 * The vendor binary /bin/voip talks to the Ralink PCM/audio-codec driver through
 * open("/dev/pcm0") + ioctl().  The QEMU Malta kernel has no such driver, so the
 * audio bring-up either aborts (NULL codec handle -> SIGSEGV) or follows a random
 * path (uninitialised ioctl result buffers).  This shim redirects /dev/pcm0 to
 * /dev/null and answers the ioctls so that the *unmodified* vendor binary takes
 * its normal Ti3100 (AIC31xx) codec path:
 *   ioctl 0x28, cmd 0x30 : AIC31xx register file (len==2 -> write reg, len==1 -> read reg)
 *   ioctl 0x28, cmd 0x38 : 16-bit "soc id" read (returns 0: no "coral" codec)
 *   ioctl 0x16 : 4-byte request/response buffer, zero-filled
 *   any other ioctl on that fd: success, buffer untouched
 * Everything else is passed through to the real syscall.  No libc is used.
 * Diagnostics: every /dev/pcm0 ioctl is logged to stderr as "PSTUB ..." lines and a
 * SIGSEGV handler dumps the register state and then terminates only the faulting
 * thread (so a hardware-dependent thread that dies does not take the process down).
 */
#define NULL ((void *)0)

static int pcm_fd = -1;
static unsigned char regs[256];
static int segv_installed;

/* ---- raw MIPS o32 syscalls ---- */
static long sys3(long n, long a, long b, long c)
{
    register long r2 __asm__("$2") = n;
    register long r4 __asm__("$4") = a;
    register long r5 __asm__("$5") = b;
    register long r6 __asm__("$6") = c;
    register long r7 __asm__("$7");
    __asm__ volatile("syscall"
                     : "+r"(r2), "=r"(r7)
                     : "r"(r4), "r"(r5), "r"(r6)
                     : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15",
                       "$24", "$25", "hi", "lo", "memory");
    return r7 ? -r2 : r2;
}

/* ---- diagnostics (stderr = fd 2) ---- */
static int log_fd = 2;
static void wr(int fd, const char *s, int n) { sys3(4004, log_fd, (long)s, n); }
static void put(const char *s) { int n = 0; while (s[n]) n++; wr(2, s, n); }
static void put_hex(unsigned long v)
{
    char b[10];
    int i;
    b[0] = '0'; b[1] = 'x';
    for (i = 0; i < 8; i++) {
        unsigned d = (unsigned)((v >> (28 - 4 * i)) & 0xf);
        b[2 + i] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
    wr(2, b, 10);
}
static void log2(const char *s, unsigned long a, unsigned long b)
{
    put("PSTUB "); put(s); put(" "); put_hex(a); put(" "); put_hex(b); put("\n");
}

/* ---- SIGSEGV register dump ---- */
extern void __pstub_restorer(void);
__asm__(".text\n.globl __pstub_restorer\n.type __pstub_restorer,@function\n"
        "__pstub_restorer:\n\tli $2, 4193\n\tsyscall\n");

static int crashes;

static void segv_handler(int sig, void *info, void *uc)
{
    static const char con[] = "/dev/console";
    unsigned char *m = (unsigned char *)uc + 20;      /* uc_mcontext = struct sigcontext */
    unsigned long *r = (unsigned long *)(m + 16);     /* sc_regs[32], 64-bit slots */
    unsigned long pc = *(unsigned long *)(m + 8);
    char name[20];
    int i, cfd;
    (void)sig; (void)info;
    for (i = 0; i < 20; i++) name[i] = 0;
    sys3(4172, 16, (long)name, 16);                   /* prctl(PR_GET_NAME) */
    cfd = (int)sys3(4005, (long)con, 1 | 0x2000, 0);  /* open("/dev/console", O_WRONLY) */
    if (cfd >= 0) log_fd = cfd;
    put("PSTUB SIGSEGV thread="); put(name); put("\n");
    log2("pc ", pc, *(unsigned long *)pc);
    log2("ra ", r[2 * 31], 0);
    log2("s0 ", r[2 * 16], r[2 * 17]);
    log2("sp ", r[2 * 29], r[2 * 28]);
    log2("a0 ", r[2 * 4], r[2 * 5]);
    log2("a2 ", r[2 * 6], r[2 * 25]);
    for (i = 0; i < 2; i++) {
        unsigned long *w = (unsigned long *)(r[2 * 29] + 4 * i);
        log2("stk", (unsigned long)w, *w);
    }
    if (cfd >= 0) { sys3(4006, cfd, 0, 0); log_fd = 2; }
    crashes++;
    if (crashes > 40) sys3(4246, 3, 0, 0);            /* exit_group: give up */
    sys3(4001, 0, 0, 0);                               /* exit(): terminate only the faulting thread */
}

static long install_sig(int signo, void *h, unsigned long flags)
{
    unsigned long act[8];
    int i, k, size = -1;
    for (i = 0; i < 8; i++) act[i] = 0;
    act[0] = (unsigned long)h;
    act[1] = 0x04000000UL | flags;                 /* SA_RESTORER | flags */
    act[2] = (unsigned long)__pstub_restorer;
    for (k = 0; k <= 64; k++) {                    /* find the sigsetsize this kernel accepts */
        if (sys3(4194, signo, 0, (long)k) == 0) { size = k; break; }
    }
    if (size < 0) { log2("sig-size-none", (unsigned long)signo, 0); return -1; }
    log2("sig-size", (unsigned long)signo, (unsigned long)size);
    return sys3(4194, signo, (long)act, (long)size);   /* rt_sigaction */
}

static long install_segv(void) { return install_sig(11, segv_handler, 0x00000004UL); } /* SA_SIGINFO */

/* SIGURG: dump the two upgrade-gate flags from the running process image:
 *   0x00C87034  UpgradeUtils_CanUpgradeWithRomVer enable flag (.data, init 1)
 *   0x00CD3A39  "allow to upgrade boot" flag (.bss, init 0) */
static void urg_handler(int sig)
{
    (void)sig;
    put("PSTUB FLAGS romcheck="); put_hex(*(unsigned long *)0x00c87034UL);
    put(" boot="); put_hex((unsigned long)*(unsigned char *)0x00cd3a39UL);
    put("\n");
}

__attribute__((constructor)) static void pstub_init(void) { log2("init", (unsigned long)install_segv(), 0); }

static void preset_regs(void)
{
    /* AIC31xx page-0 values: identification registers expected by aic31xx_check()
     * and a powered-up DAC register (5) so that the codec is detected. */
    regs[0x04] = 0x07;
    regs[0x05] = 0x30;
    regs[0x06] = 0x0e;
    regs[0x0b] = 0x82;
    regs[0x0c] = 0x87;
}

static int path_is(const char *path, const char *want)
{
    int i = 0;
    while (want[i]) {
        if (path[i] != want[i]) return 0;
        i++;
    }
    return path[i] == '\0';
}

int open(const char *path, int flags, int mode)
{
    static const char pcm[] = "/dev/pcm0";
    static const char nul[] = "/dev/null";
    int i, is_pcm = 1;
    if (!segv_installed) {
        log2("init", (unsigned long)install_segv(), 1);
        log2("urg", (unsigned long)install_sig(23, urg_handler, 0), 0);
        segv_installed = 1;
    }
    if (path == NULL) return (int)sys3(4005, (long)path, flags, mode);
    for (i = 0; i < 9; i++) {
        if (path[i] != pcm[i]) { is_pcm = 0; break; }
    }
    if (is_pcm && path[9] != '\0') is_pcm = 0;
    if (is_pcm) {
        long fd = sys3(4005, (long)nul, 2 | 0x2000, 0);   /* O_RDWR|O_LARGEFILE */
        if (fd >= 0) { pcm_fd = (int)fd; preset_regs(); }
        log2("open-pcm", (unsigned long)fd, 0);
        urg_handler(0);
        return (int)fd;
    }
    /* The vendor binary also opens the serial console (/dev/ttyS0) and reconfigures
     * its termios (VMIN=0), which makes the guest's init shell (PID 1) see EOF and
     * exit -> kernel panic.  Keep the console untouched: redirect to /dev/null. */
    if (path_is(path, "/dev/ttyS0") || path_is(path, "/dev/ttyS1") || path_is(path, "/dev/console")) {
        long fd = sys3(4005, (long)nul, flags, mode);
        log2("open-tty", (unsigned long)fd, 0);
        return (int)fd;
    }
    return (int)sys3(4005, (long)path, flags, mode);
}

int close(int fd)
{
    if (fd == pcm_fd) pcm_fd = -1;
    return (int)sys3(4006, fd, 0, 0);
}

int ioctl(int fd, unsigned long req, void *arg)
{
    if (fd >= 0 && fd == pcm_fd) {
        unsigned char *p = (unsigned char *)arg;
        if (req == 0x28 && p != NULL) {
            unsigned short cmd = (unsigned short)(p[0] | (p[1] << 8));
            unsigned short len = (unsigned short)(p[2] | (p[3] << 8));
            unsigned char reg = p[6];
            if (cmd == 0x30) {
                if (len == 2) regs[reg] = p[7];
                else p[7] = regs[reg];
            } else if (cmd == 0x38) {
                p[7] = 0;
                p[8] = 0;
            }
            log2("reg", (unsigned long)reg, (unsigned long)len | ((unsigned long)p[7] << 8) | ((unsigned long)cmd << 16));
            return 0;
        }
        log2("ioctl", req, (unsigned long)arg);
        if (req == 0x16 && (unsigned long)arg >= 0x10000UL) {
            p[0] = 0; p[1] = 0; p[2] = 0; p[3] = 0;
            return 0;
        }
        return 0;
    }
    return (int)sys3(4054, fd, (long)req, (long)arg);
}
