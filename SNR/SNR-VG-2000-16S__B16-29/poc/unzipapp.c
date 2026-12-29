/* Lab stand-in for two baseline utilities of the SNR-VG-2000-16S (Dinstar DAG platform) that the
 * update package B16-29 does not contain: /flash/apps/unzipapp and /flash/apps/checkldf.
 *
 *   unzipapp <in.ldf> <out>   check the 0x30-byte "ldf" header, write the payload
 *   checkldf  <file.ldf>      the same check, no output
 *
 * Both are only called by the vendor scripts (startapp.sh lines 127/297/356, upgrade.sh lines
 * 103/111). Their real behaviour is unknown; the stand-in enforces the two header properties
 * that hold for all three ldf containers of this package (verified with poc/ldfcheck.py):
 * the word at +0x04 is 0x00070053 and the CRC-16/XMODEM (poly 0x1021, init 0) stored at +0x18
 * covers the stored gzip bytes behind the header. Nothing else is verified. argv[0] selects the
 * mode. Freestanding (no libc), statically linked for ARMv7. Derived from the B08-18 lab.
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

#define SYS_read 3
#define SYS_write 4
#define SYS_open 5
#define SYS_close 6
#define SYS_unlink 10
#define SYS_exit 1
#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0100
#define O_TRUNC 01000

static long sys3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory", "cc");
    return r0;
}

static long xopen(const char *p, long fl) { return sys3(SYS_open, (long)p, fl, 0644); }
static long xread(long fd, void *b, long n) { return sys3(SYS_read, fd, (long)b, n); }
static long xwrite(long fd, const void *b, long n) { return sys3(SYS_write, fd, (long)b, n); }
static void xexit(int c) { sys3(SYS_exit, c, 0, 0); for (;;) {} }

static u32 be32(const u8 *p) { return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3]; }

static u16 crc16_xmodem(const u8 *p, u32 n)
{
    static u16 tab[256];
    static int init;
    u16 crc = 0;
    u32 i;
    if (!init) {
        for (i = 0; i < 256; i++) {
            u16 c = (u16)(i << 8);
            int k;
            for (k = 0; k < 8; k++)
                c = (u16)((c & 0x8000) ? (c << 1) ^ 0x1021 : (c << 1));
            tab[i] = c;
        }
        init = 1;
    }
    while (n--)
        crc = (u16)((crc << 8) ^ tab[((crc >> 8) ^ *p++) & 0xff]);
    return crc;
}

static char msg[1024];
static u32 ml;
static void s(const char *t) { while (*t) msg[ml++] = *t++; }
static void hx(u32 v, int digits)
{
    int i;
    s("0x");
    for (i = 4 * (digits - 1); i >= 0; i -= 4) {
        u32 d = (v >> i) & 0xf;
        msg[ml++] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
}
static void dec(u32 v)
{
    char t[12];
    int i = 0;
    do { t[i++] = (char)('0' + v % 10); v /= 10; } while (v);
    while (i) msg[ml++] = t[--i];
}

static u8 buf[64u << 20];

static int endswith(const char *a, const char *b)
{
    const char *p = a;
    while (*p) p++;
    const char *q = b;
    while (*q) q++;
    if (q - b > p - a) return 0;
    while (q != b) if (*--p != *--q) return 0;
    return 1;
}

int cmain(long *sp)
{
    long argc = sp[0];
    char **argv = (char **)(sp + 1);
    int check = argc > 0 && endswith(argv[0], "checkldf");
    long fd, n, total = 0, want, w1, type, crc, ofd, off;
    if (argc < (check ? 2 : 3)) {
        s(check ? "checkldf: usage: checkldf <file.ldf>\n" : "unzipapp: usage: unzipapp <in.ldf> <out>\n");
        xwrite(2, msg, ml);
        xexit(2);
    }
    fd = xopen(argv[1], O_RDONLY);
    if (fd < 0) {
        s("ldf check: cannot open "); s(argv[1]); s("\n");
        xwrite(2, msg, ml);
        xexit(1);
    }
    for (;;) {
        n = xread(fd, buf + total, (long)sizeof buf - total);
        if (n <= 0) break;
        total += n;
    }
    sys3(SYS_close, fd, 0, 0);
    if (total <= 0x30) {
        s("ldf check: file too short\n");
        xwrite(2, msg, ml);
        xexit(1);
    }
    w1 = be32(buf + 4);
    type = be32(buf + 8);
    want = be32(buf + 0x18);
    crc = crc16_xmodem(buf + 0x30, (u32)(total - 0x30));
    s(check ? "checkldf: " : "unzipapp: ");
    s(argv[1]);
    s(" size="); dec((u32)total);
    s(" product_word="); hx((u32)w1, 8);
    s(" type="); hx((u32)type, 8);
    s(" crc="); hx((u32)crc, 4);
    s(" header="); hx((u32)(want & 0xffff), 4);
    if ((u32)crc != (want & 0xffff) || (u32)w1 != 0x00070053u) {
        s("  -> REJECT (ldf header/CRC16 mismatch)\n");
        xwrite(2, msg, ml);
        xexit(1);
    }
    s("  -> OK\n");
    xwrite(2, msg, ml);
    if (check) xexit(0);
    ofd = xopen(argv[2], O_WRONLY | O_CREAT | O_TRUNC);
    if (ofd < 0) xexit(1);
    for (off = 0x30; off < total; off += n) {
        long left = total - off;
        n = xwrite(ofd, buf + off, left > 65536 ? 65536 : left);
        if (n <= 0) { sys3(SYS_close, ofd, 0, 0); sys3(SYS_unlink, (long)argv[2], 0, 0); xexit(1); }
    }
    sys3(SYS_close, ofd, 0, 0);
    xexit(0);
    return 0;
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\n\tb cmain");
}
