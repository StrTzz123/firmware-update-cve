/* B15-17 PoC: run the vendor's own libota.so integrity routines on a Fanvil '.z' image (qemu-arm, user mode).
 *
 * The harness contains no crypto and no CRC code of its own: every check below is a call into the
 * firmware's unmodified /lib/libota.so (sha256 47c2e2fd...), mirroring the control flow of
 *   ota_isValidTypeHdr            (thumb 0x5283): magic 0x7d9f8001, ota_CrcTypeHdr(hdr) == hdr->crc, type == 0
 *   ota_ProgramBin                (thumb 0x5f71): ota_CrcBinHdr(hdr) == hdr[0x104], then per entry
 *                                                crc32_noinv(payload) == entry.crc (vendor: compared after pwrite)
 *   unifirmware handler           (thumb 0x655c): uniTypeHdr magic 0x8ca09112 / type 1 / ota_Crc,
 *                                                uniPidHdr ota_Crc, then ota_ProgramBin again for packet B
 * Freestanding: raw EABI syscalls only (open/read/write/exit), so no libc runtime is linked into the harness.
 */
typedef unsigned int u32;
typedef unsigned char u8;

extern void ota_ntoh_TypeHdr(void *hdr);                        /* libota.so 0x763b */
extern u32  ota_CrcTypeHdr(const void *hdr);                    /* libota.so 0x73dd */
extern void ota_ntoh_BinHdr(void *hdr);                         /* libota.so 0x76bb */
extern u32  ota_CrcBinHdr(const void *hdr);                     /* libota.so 0x73fb */
extern u32  ota_crc32_noinv(u32 crc, const void *buf, u32 len); /* libota.so 0x7389 */
extern void ota_ntoh_uniTypeHdr(void *hdr);                     /* libota.so 0x75eb */
extern void ota_ntoh_uniPidHdr(void *hdr);                      /* libota.so 0x756b */
extern u32  ota_Crc(const void *hdr, u32 len);                  /* libota.so 0x741b: crc32_noinv(0xffffffff, hdr, len - 4) */

static long sys3(long nr, long a, long b, long c)
{
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}
#define sys_open(p, f)    sys3(5,  (long)(p), (long)(f), 0)
#define sys_read(f, b, n) sys3(3,  (long)(f), (long)(b), (long)(n))
#define sys_write(f, b, n) sys3(4, (long)(f), (long)(b), (long)(n))
#define sys_exit(c)       sys3(1,  (long)(c), 0, 0)

static u8 buf[0x4000] __attribute__((aligned(8)));
static u8 th[12] __attribute__((aligned(8)));      /* TypeHdr */
static u8 uh[0x20] __attribute__((aligned(8)));    /* uniTypeHdr */
static u8 ph[0x18] __attribute__((aligned(8)));    /* uniPidHdr */
static u8 bh[0x108] __attribute__((aligned(8)));   /* BinHdr */
static char out[8192];
static int olen;
static void puts_(const char *s) { while ((out[olen++] = *s++)) {} olen--; }
static void putx(u32 v)
{
    static const char h[] = "0123456789abcdef";
    int i; puts_("0x");
    for (i = 28; i >= 0; i -= 4) { out[olen++] = h[(v >> i) & 15]; }
}
static void putd(u32 v)
{
    char t[12]; int n = 0;
    do { t[n++] = '0' + v % 10; v /= 10; } while (v);
    while (n) out[olen++] = t[--n];
}
static void flush(void) { sys_write(1, out, olen); olen = 0; }

static int read_exact(int fd, u8 *p, u32 n)
{
    u32 got = 0;
    while (got < n) {
        long r = sys_read(fd, p + got, n - got);
        if (r <= 0) return -1;
        got += (u32)r;
    }
    return 0;
}

static int type_hdr(int fd, const char *tag)          /* ota_isValidTypeHdr */
{
    u32 *T = (u32 *)th, c;
    if (read_exact(fd, th, 12)) return -1;
    ota_ntoh_TypeHdr(th);
    puts_(tag); puts_(" TypeHdr magic="); putx(T[0]); puts_(" type="); putx(T[1]);
    puts_(" crc(stored)="); putx(T[2]); c = ota_CrcTypeHdr(th);
    puts_(" crc(ota_CrcTypeHdr)="); putx(c);
    if (T[0] != 0x7d9f8001u) { puts_("  => REJECT (magic)\n"); return 0; }
    if (c != T[2])           { puts_("  => REJECT (TypeHdr crc)\n"); return 0; }
    if (T[1] != 0)           { puts_("  => REJECT (type != 0)\n"); return 0; }
    puts_("  => accepted by ota_isValidTypeHdr\n");
    return 1;
}

static int bin_entries(int fd, const char *tag)       /* ota_ProgramBin */
{
    u32 *B = (u32 *)bh, c;
    int i, ok = 1;
    if (read_exact(fd, bh, 0x108)) return -1;
    ota_ntoh_BinHdr(bh);
    c = ota_CrcBinHdr(bh);
    puts_(tag); puts_(" BinHdr crc(ota_CrcBinHdr)="); putx(c); puts_(" crc(stored @+0x104)="); putx(B[0x104 / 4]);
    if (c != B[0x104 / 4]) { puts_("  => REJECT (APP file header bad crc)\n"); return 0; }
    puts_("  => accepted (header crc)\n");
    for (i = 0; i < 11; i++) {
        u32 ref = B[3 * i], size = B[3 * i + 1], id = B[3 * i + 2], crc = 0xffffffffu, left = size;
        if (!size) break;                              /* terminator {0xffffffff, 0, 11} */
        while (left) {
            u32 n = left > sizeof buf ? sizeof buf : left;
            if (read_exact(fd, buf, n)) { puts_("short read\n"); flush(); sys_exit(3); }
            crc = ota_crc32_noinv(crc, buf, n);
            left -= n;
        }
        puts_(tag); puts_(" entry id="); putd(id); puts_(" size="); putx(size);
        puts_(" crc32_noinv(payload)="); putx(crc); puts_(" crc(stored)="); putx(ref);
        if (crc != ref) { puts_("  => REJECT (payload crc mismatch)\n"); ok = 0; break; }
        puts_("  => accepted (payload crc)\n");
        flush();
    }
    return ok;
}

static int check(const char *path)
{
    int fd, r, ok = 1;
    fd = (int)sys_open(path, 0);
    puts_("file   : "); puts_(path); puts_("\n");
    if (fd < 0) { puts_("open failed\n"); return 2; }
    if (read_exact(fd, buf, 0x60)) return 3;            /* magic + packet header + BINN header (CGI/XGUI part) */

    r = type_hdr(fd, "[A]"); flush();                   /* ota_isValidTypeHdr */
    if (r <= 0) sys_exit(1);
    r = bin_entries(fd, "[A]"); flush();                /* ota_ProgramBin, packet A */
    if (r <= 0) { puts_("RESULT : image rejected by libota.so\n"); flush(); sys_exit(1); }

    /* unifirmware handler 0x655c: fread(0x20) -> ota_ntoh_uniTypeHdr -> magic/type/ota_Crc */
    {
        u32 *U = (u32 *)uh, *P = (u32 *)ph, c;
        if (read_exact(fd, uh, 0x20)) return 3;
        ota_ntoh_uniTypeHdr(uh);
        puts_("[B] uniTypeHdr magic="); putx(U[0]); puts_(" type="); putx(U[1]); puts_(" count="); putd(U[2]);
        c = ota_Crc(uh, 0x20);
        puts_(" crc(ota_Crc)="); putx(c); puts_(" crc(stored)="); putx(U[7]);
        if (U[0] != 0x8ca09112u || U[1] != 1 || c != U[7]) { puts_("  => REJECT (unifirm file header)\n"); ok = 0; }
        else puts_("  => accepted\n");
        if (read_exact(fd, ph, 0x18)) return 3;
        ota_ntoh_uniPidHdr(ph);
        c = ota_Crc(ph, 0x18);
        puts_("[B] uniPidHdr  pid=\"");
        {   u8 *q = (u8 *)ph; int k; for (k = 0; k < 4; k++) out[olen++] = (q[k] >= 32 && q[k] < 127) ? q[k] : '?'; }
        puts_("\" crc(ota_Crc)="); putx(c); puts_(" crc(stored)="); putx(P[0x14 / 4]);
        if (c != P[0x14 / 4]) { puts_("  => REJECT (unifirm pid header bad crc)\n"); ok = 0; }
        else puts_("  => accepted (pid gate = memcmp with the 4-byte device pid from flash)\n");
        flush();
        if (!ok) { puts_("RESULT : image rejected by libota.so\n"); flush(); sys_exit(1); }
    }
    r = bin_entries(fd, "[B]"); flush();                /* ota_ProgramBin, packet B */
    if (r <= 0) { puts_("RESULT : image rejected by libota.so\n"); flush(); sys_exit(1); }
    puts_("RESULT : image passes every integrity check in libota.so (no signature is verified anywhere)\n");
    flush();
    sys_exit(0);
    return 0;
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\n\tadd r0, r0, #4\n\tb run\n");
}
int run(char **argv)
{
    olen = 0;
    puts_("vendor libota.so integrity checks (unmodified firmware code, ARMv7 hard-float, glibc 2.30)\n");
    return check(argv[1]);
}
