/*
 * fwverify_shim.c - freestanding MIPS32r2 LD_PRELOAD shim (no libc, raw syscalls).
 *
 * Purpose: drive the DIR-842S vendor's OWN firmware-authentication function
 *   d_firmware_open()  (usr/lib/libglobal.so, 0x2f19c)  on one firmware image inside the
 *   emulated rootfs and report its verdict. The image path is read from
 *   /tmp/fwverify_target (one line).
 *
 * What is vendor code and what is shim:
 *   - d_arch_init() and d_firmware_open() and everything they call (size gate,
 *     magic/version check, MD5(key||image) computation, memcmp, chunk-table parse,
 *     syslog messages) is the unmodified vendor library.
 *   - d_mtd_get_size() is interposed because the emulated Malta board has no MTD
 *     flash; it answers with a fixed 16 MiB partition size. It is only the
 *     "does the image fit the flash partition" gate, not a signature check.
 *     Build with -DNO_MTD_STUB for a control run that uses the real (failing) query.
 *   - the shim prints a few lines and exits.
 *
 * build: clang --target=mipsel-linux-gnu -march=mips32r2 -mabi=32 -msoft-float -fPIC -O2 \
 *        -fno-builtin -fno-stack-protector -nostdlib -shared -fuse-ld=lld \
 *        -Wl,--build-id=none -o fwverify_shim.so fwverify_shim.c
 */
typedef unsigned int u32;
typedef unsigned char u8;
typedef int (*open_fn)(const char *, void *);

#define SYS_exit   4001
#define SYS_read   4003
#define SYS_write  4004
#define SYS_open   4005
#define SYS_close  4006

#define FWOPEN_OFF   0x2f19c   /* d_firmware_open in libglobal.so */
#define ARCHINIT_OFF 0x131ac   /* d_arch_init   in libglobal.so   */
#define MTD_STUB_SIZE (16 * 1024 * 1024)
#define TARGET_FILE "/tmp/fwverify_target"

static inline long sys3(long n, long a, long b, long c) {
    register long r2 __asm__("$2") = n;
    register long r4 __asm__("$4") = a;
    register long r5 __asm__("$5") = b;
    register long r6 __asm__("$6") = c;
    register long r7 __asm__("$7");
    __asm__ volatile("syscall"
                     : "+r"(r2), "=r"(r7)
                     : "r"(r4), "r"(r5), "r"(r6)
                     : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14",
                       "$15", "$24", "$25", "$31", "memory");
    return r7 ? -r2 : r2;
}

static void out(const char *s) {
    long n = 0;
    while (s[n]) n++;
    sys3(SYS_write, 1, (long)s, n);
}

static void out_hex(u32 v) {
    char b[12];
    int i;
    b[0] = '0'; b[1] = 'x';
    for (i = 0; i < 8; i++) {
        u32 d = (v >> (28 - 4 * i)) & 0xf;
        b[2 + i] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
    b[10] = '\n'; b[11] = 0;
    out(b);
}

static void out_dec(long v) {
    char b[16];
    int i = 15, neg = 0;
    unsigned long u;
    b[15] = 0;
    if (v < 0) { neg = 1; u = (unsigned long)(-v); } else { u = (unsigned long)v; }
    if (u == 0) b[--i] = '0';
    while (u) { b[--i] = (char)('0' + (u % 10)); u /= 10; }
    if (neg) b[--i] = '-';
    out(&b[i]);
}

static void zero(void *p, unsigned long n) {
    u8 *q = (u8 *)p;
    while (n--) *q++ = 0;
}

static int hexval(char c) {
    if (c >= '0' && c <= '9') return c - '0';
    if (c >= 'a' && c <= 'f') return c - 'a' + 10;
    if (c >= 'A' && c <= 'F') return c - 'A' + 10;
    return -1;
}

static int has(const char *s, int n, const char *needle) {
    int i, j;
    for (i = 0; i + 12 <= n; i++) {
        for (j = 0; j < 12; j++) if (s[i + j] != needle[j]) break;
        if (j == 12) return 1;
    }
    return 0;
}

static char maps[65536];

/* lowest mapping of libglobal.so with file offset 0 = load base of the library */
static u32 find_libglobal(void) {
    long fd, n;
    int i;
    u32 base = 0;
    fd = sys3(SYS_open, (long)"/proc/self/maps", 0, 0);
    if (fd < 0) return 0;
    n = sys3(SYS_read, fd, (long)maps, (long)(sizeof(maps) - 1));
    sys3(SYS_close, fd, 0, 0);
    if (n <= 0) return 0;
    maps[n] = 0;
    for (i = 0; i < n;) {
        int e = i, p = i, digits = 0, sp = 0, q, k, off_zero = 1;
        u32 v = 0;
        while (e < n && maps[e] != '\n') e++;
        while (p < e && hexval(maps[p]) >= 0 && digits < 8) { v = (v << 4) | (u32)hexval(maps[p]); p++; digits++; }
        q = i;
        /* the file-offset field follows "start-end perms " */
        while (q < e && sp < 2) { if (maps[q] == ' ') sp++; q++; }
        for (k = q; k < e && maps[k] != ' '; k++) if (maps[k] != '0') off_zero = 0;
        if (off_zero && has(&maps[i], e - i, "libglobal.so")) {
            if (base == 0 || v < base) base = v;
        }
        i = e + 1;
    }
    return base;
}

/* call a vendor PIC function (MIPS o32: callee computes $gp from $t9/$25); restore our $gp */
static int call_vendor(open_fn fn, const char *path, void *ctx) {
    register const char *r4 __asm__("$4") = path;
    register void *r5 __asm__("$5") = ctx;
    register open_fn r25 __asm__("$25") = fn;
    register long r2 __asm__("$2"), r3 __asm__("$3"), r6 __asm__("$6"), r7 __asm__("$7");
    register long r8 __asm__("$8"), r9 __asm__("$9"), r10 __asm__("$10"), r11 __asm__("$11");
    register long r12 __asm__("$12"), r13 __asm__("$13"), r14 __asm__("$14"), r15 __asm__("$15");
    register long r16 __asm__("$16"), r24 __asm__("$24"), r31 __asm__("$31");
    __asm__ volatile(
        "move $16, $gp\n\t"
        "jalr $25\n\t"
        "nop\n\t"
        "move $gp, $16\n\t"
        : "=r"(r2), "=r"(r3), "=r"(r6), "=r"(r7), "=r"(r8), "=r"(r9), "=r"(r10), "=r"(r11),
          "=r"(r12), "=r"(r13), "=r"(r14), "=r"(r15), "=r"(r16), "=r"(r24), "=r"(r31),
          "+r"(r4), "+r"(r5), "+r"(r25)
        :
        : "memory");
    return (int)r2;
}

#ifndef NO_MTD_STUB
/* flash partition size gate: no MTD on the emulated Malta board */
__attribute__((visibility("default"))) int d_mtd_get_size(const char *name) {
    (void)name;
    return MTD_STUB_SIZE;
}
#endif

__attribute__((constructor, used)) static void shim_run(void) {
    static char target[256];
    u32 base;
    int r, n, i;
    long fd;

    fd = sys3(SYS_open, (long)TARGET_FILE, 0, 0);
    if (fd < 0) {
        out("[shim] ERROR: cannot open " TARGET_FILE "\n");
        sys3(SYS_exit, 2, 0, 0);
    }
    n = (int)sys3(SYS_read, fd, (long)target, (long)(sizeof(target) - 1));
    sys3(SYS_close, fd, 0, 0);
    if (n <= 0) { out("[shim] ERROR: empty " TARGET_FILE "\n"); sys3(SYS_exit, 2, 0, 0); }
    for (i = 0; i < n && target[i] != '\n' && target[i] != '\r'; i++) { }
    target[i] = 0;

    base = find_libglobal();
    out("[shim] libglobal.so load base = ");
    out_hex(base);
    if (base == 0) {
        out("[shim] ERROR: libglobal.so not mapped\n");
        sys3(SYS_exit, 2, 0, 0);
    }
    out("[shim] calling vendor d_arch_init(\"libarch.so\") (as /sbin/init does)\n");
    r = call_vendor((open_fn)(base + ARCHINIT_OFF), "libarch.so", (void *)0);
    out("[shim] d_arch_init returned ");
    out_dec(r);
    out("\n");
#ifdef NO_MTD_STUB
    out("[shim] d_mtd_get_size() NOT interposed (control run)\n");
#else
    out("[shim] d_mtd_get_size() interposed -> 16777216 (no MTD flash on emulated board)\n");
#endif
    out("[shim] === calling vendor d_firmware_open(");
    out(target);
    out(")\n");
    {
        u8 ctx[0x40];
        zero(ctx, sizeof(ctx));
        r = call_vendor((open_fn)(base + FWOPEN_OFF), target, ctx);
    }
    out("[shim] d_firmware_open returned ");
    out_dec(r);
    out(r ? "   => image PASSED all checks (accepted for flashing)\n"
          : "   => image rejected\n");
    out("[shim] done\n");
    sys3(SYS_exit, 0, 0, 0);
    for (;;) { }
}
