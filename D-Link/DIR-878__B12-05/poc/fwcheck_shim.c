/* fwcheck_shim.c -- freestanding mipsel LD_PRELOAD harness (no libc, raw syscalls).
 *
 * Purpose: run the VENDOR's own exported d_firmware_check() from
 * rootfs/usr/lib/libglobal.so (D-Link DIR-878 4.0.1) on image files inside QEMU.
 *
 * Build:
 *   clang --target=mipsel-linux-gnu -march=mips32r2 -mfloat-abi=soft -fPIC -nostdlib \
 *         -shared -fuse-ld=lld -DMTD_SIZE=0x1000000 -o fwcheck_shim.so fwcheck_shim.c
 * Run (guest):
 *   LD_PRELOAD=/path/fwcheck_shim.so /usr/bin/dmsc   (paths listed in /tmp/fwcheck_files)
 *
 * The harness only:
 *   - reads each file into a buffer,
 *   - calls the unmodified vendor function d_firmware_check(buf, size),
 *   - prints the return value, then exits before the host program's main().
 * It interposes exactly one symbol: d_mtd_get_size() (libmtd). On hardware that
 * query returns the flash partition size via ioctl(MEMGETINFO) on /dev/mtdN;
 * the QEMU guest has no MTD device, so the harness answers a fixed size.
 * No vendor file is modified.
 */
typedef unsigned long size_t;

#define SYS_read 4003
#define SYS_write 4004
#define SYS_open 4005
#define SYS_close 4006
#define SYS_exit_group 4246
#define O_RDONLY 0

#ifndef FWCHECK_LIST
#define FWCHECK_LIST "/tmp/fwcheck_files"
#endif

#ifndef MTD_SIZE
#define MTD_SIZE 0x1000000
#endif

static long sys(long n, long a, long b, long c)
{
    register long v0 asm("$2") = n;
    register long a0 asm("$4") = a;
    register long a1 asm("$5") = b;
    register long a2 asm("$6") = c;
    register long a3 asm("$7");
    /* Raw MIPS o32 convention (no libc wrapper): on error the kernel/qemu return
     * $a3 = 1 and $v0 = errno; on success $a3 = 0 and $v0 = result. */
    asm volatile("syscall"
                 : "+r"(v0), "=r"(a3)
                 : "r"(a0), "r"(a1), "r"(a2)
                 : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13",
                   "$14", "$15", "$24", "$25", "hi", "lo", "memory");
    return a3 ? -v0 : v0;
}

static size_t slen(const char *s)
{
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

static void out(const char *s) { sys(SYS_write, 1, (long)s, (long)slen(s)); }

static void out_dec(unsigned long v)
{
    char b[24];
    int i = 23;
    b[i] = 0;
    if (!v) b[--i] = '0';
    while (v) { b[--i] = (char)('0' + v % 10); v /= 10; }
    out(&b[i]);
}

static void out_hex(unsigned long v)
{
    char b[20];
    int i;
    out("0x");
    for (i = 7; i >= 0; i--) {
        unsigned d = (unsigned)((v >> (i * 4)) & 0xf);
        char c = (char)(d < 10 ? '0' + d : 'a' + d - 10);
        sys(SYS_write, 1, (long)&c, 1);
    }
    (void)b;
}

static unsigned char image_buf[10u << 20];

/* ---- call into libglobal.so ------------------------------------------------
 * MIPS SVR4 PIC: the callee computes its own $gp from $t9 (function address):
 *   d_firmware_check prologue: lui $gp,5 ; addiu $gp,$gp,0x6b4c ; addu $gp,$gp,$25
 * so libglobal's _gp = d_firmware_check + 0x56b4c (= .got 0xa27e0 + 0x7ff0).
 * The caller must set $t9 and $gp accordingly; s0/s1 keep our own $gp/$ra.
 */
__asm__(
    ".text\n"
    ".set noreorder\n"
    ".globl call_fwcheck\n"
    ".type call_fwcheck,@function\n"
    "call_fwcheck:\n"
    "  addiu $sp, $sp, -24\n"
    "  move  $17, $ra\n"
    "  move  $16, $28\n"
    "  lw    $25, %call16(d_firmware_check)($28)\n"
    "  lui   $24, 5\n"
    "  addiu $28, $24, 0x6b4c\n"
    "  addu  $28, $28, $25\n"
    "  jalr  $25\n"
    "  nop\n"
    "  move  $28, $16\n"
    "  move  $ra, $17\n"
    "  addiu $sp, $sp, 24\n"
    "  jr    $ra\n"
    "  nop\n"
    ".set reorder\n");
extern int call_fwcheck(void *buf, size_t size);

/* ---- the one interposed symbol ---------------------------------------------- */
int d_mtd_get_size(const char *name)
{
    out("[harness] d_mtd_get_size(arg=");
    out_hex((unsigned long)name);
    out(") -> ");
    out_dec((unsigned long)MTD_SIZE);
    out(" (shim: guest has no /dev/mtd)\n");
    return MTD_SIZE;
}

/* ---- driver ------------------------------------------------------------------ */
static char listbuf[8192];

__attribute__((constructor)) static void harness_main(void)
{
    long fd, n;
    size_t total;
    char *p, *end;
    int rc;

    out("[harness] fwcheck_shim loaded into vendor /usr/bin/dmsc (libglobal.so)\n");
    fd = sys(SYS_open, (long)FWCHECK_LIST, O_RDONLY, 0);
    if (fd < 0) { out("[harness] cannot open " FWCHECK_LIST "\n"); sys(SYS_exit_group, 1, 0, 0); }
    n = sys(SYS_read, fd, (long)listbuf, sizeof(listbuf) - 1);
    sys(SYS_close, fd, 0, 0);
    if (n <= 0) { out("[harness] cannot read " FWCHECK_LIST "\n"); sys(SYS_exit_group, 1, 0, 0); }
    listbuf[n] = 0;
    p = listbuf;

    while (*p) {
        end = p;
        while (*end && *end != '\n') end++;
        if (*end == '\n') *end++ = 0;

        fd = sys(SYS_open, (long)p, O_RDONLY, 0);
        if (fd < 0) { out("[harness] open failed: "); out(p); out("\n"); p = end; continue; }
        total = 0;
        for (;;) {
            n = sys(SYS_read, fd, (long)(image_buf + total), 65536);
            if (n <= 0) break;
            total += (size_t)n;
        }
        sys(SYS_close, fd, 0, 0);
        out("[harness] file=");
        out(p);
        out(" size=");
        out_dec(total);
        out("\n");
        rc = call_fwcheck(image_buf, total);
        out("[harness] d_firmware_check() returned ");
        out_dec((unsigned long)rc);
        out(rc == 2 ? "  (2 = accepted)\n" : "  (0 = rejected)\n");
        p = end;
    }
    sys(SYS_exit_group, 0, 0, 0);
}
