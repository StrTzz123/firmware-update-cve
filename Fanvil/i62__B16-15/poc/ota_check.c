/* B16-15 PoC: run the vendor's own libota.so integrity routines on a Fanvil '.z' image (qemu-arm, user mode).
 *
 * The harness contains no crypto and no CRC code of its own: every check below is a call into the
 * firmware's unmodified /lib/libota.so (sha256 c0c54813...) and mirrors the control flow of
 *   ota_isValidTypeHdr (thumb 0x4ccc): fread(12), ota_ntoh_TypeHdr, magic 0x7d9f8001,
 *                                    ota_CrcTypeHdr(hdr) == hdr->crc, type == 0
 *   ota_ProgramBin    (thumb 0x5828): fread(0x108), ota_ntoh_BinHdr, ota_CrcBinHdr(hdr) == hdr[0x104],
 *                                    then per entry crc32_noinv(payload) == entry.crc
 *                                    (vendor order: ota_ProgramImage writes the bytes first, the compare
 *                                    at 0x5b9c comes afterwards)
 * These two functions are the whole integrity gate on every update path: ota_file_upgrade_from_fp
 * (0x5c90) and ota-upgrade-cgi (0x11bfe / 0x11c60) call exactly them before ota_switchSides.
 * Freestanding: raw EABI syscalls only (open/read/write/exit), so no libc runtime is needed.
 */
typedef unsigned int u32;
typedef unsigned char u8;

extern void ota_ntoh_TypeHdr(void *hdr);                        /* libota.so 0x65fc */
extern void ota_ntoh_BinHdr(void *hdr);                         /* libota.so 0x667c */
extern u32  ota_CrcTypeHdr(const void *hdr);                    /* libota.so 0x64cc */
extern u32  ota_CrcBinHdr(const void *hdr);                     /* libota.so 0x64ec */
extern u32  ota_crc32_noinv(u32 crc, const void *buf, u32 len); /* libota.so 0x6478 */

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

static u8 buf[0x4000] __attribute__((aligned(8)));   /* same chunk size ota_ProgramImage uses */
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

static int check(const char *path)
{
    u8 th[12] __attribute__((aligned(8)));
    static u8 bh[0x108] __attribute__((aligned(8)));
    u32 *T = (u32 *)th, *B = (u32 *)bh;
    int fd, i, ok = 1;
    fd = (int)sys_open(path, 0);
    puts_("file   : "); puts_(path); puts_("\n");
    if (fd < 0) { puts_("open failed\n"); return 2; }
    if (read_exact(fd, buf, 0x60)) return 3;              /* magic + packet header + BINN header (CGI part) */

    /* --- ota_isValidTypeHdr: fread(12) -> ota_ntoh_TypeHdr -> magic / crc / type --- */
    if (read_exact(fd, th, 12)) return 3;
    ota_ntoh_TypeHdr(th);
    puts_("TypeHdr: magic="); putx(T[0]); puts_(" type="); putx(T[1]); puts_(" crc(stored)="); putx(T[2]);
    {   u32 c = ota_CrcTypeHdr(th);
        puts_(" crc(ota_CrcTypeHdr)="); putx(c);
        if (T[0] != 0x7d9f8001u) { puts_("  -> REJECT (magic)"); ok = 0; }
        else if (c != T[2])       { puts_("  -> REJECT (TypeHdr crc)"); ok = 0; }
        else if (T[1] != 0)       { puts_("  -> REJECT (type != 0)"); ok = 0; }
        else puts_("  -> accepted by ota_isValidTypeHdr");
    }
    puts_("\n");
    if (!ok) { flush(); sys_exit(1); }

    /* --- ota_ProgramBin: fread(0x108) -> ota_ntoh_BinHdr -> ota_CrcBinHdr == hdr[0x104] --- */
    if (read_exact(fd, bh, 0x108)) return 3;
    ota_ntoh_BinHdr(bh);
    {   u32 c = ota_CrcBinHdr(bh);
        puts_("BinHdr : crc(ota_CrcBinHdr)="); putx(c); puts_(" crc(stored @+0x104)="); putx(B[0x104 / 4]);
        if (c != B[0x104 / 4]) { puts_("  -> REJECT (APP file header bad crc)"); ok = 0; }
        else puts_("  -> accepted (header crc)");
    }
    puts_("\n");
    if (!ok) { flush(); sys_exit(1); }

    /* --- payload entries: {crc, size, id} x 11; vendor streams payload to flash and sums ota_crc32_noinv --- */
    for (i = 0; i < 11; i++) {
        u32 ref = B[3 * i], size = B[3 * i + 1], id = B[3 * i + 2], crc = 0xffffffffu, left = size;
        if (!size) break;
        while (left) {
            u32 n = left > sizeof buf ? sizeof buf : left;
            if (read_exact(fd, buf, n)) { puts_("short read\n"); flush(); sys_exit(3); }
            crc = ota_crc32_noinv(crc, buf, n);
            left -= n;
        }
        puts_("entry"); putd(i); puts_("(id "); putd(id); puts_("): size="); putx(size);
        puts_(" crc32_noinv(payload)="); putx(crc); puts_(" crc(stored)="); putx(ref);
        if (crc != ref) { puts_("  -> REJECT (payload crc mismatch)"); ok = 0; }
        else puts_("  -> accepted (payload crc)");
        puts_("\n");
        flush();
        if (!ok) break;
    }
    puts_(ok ? "RESULT : image passes every integrity check in libota.so (no signature is verified anywhere)\n"
             : "RESULT : image rejected by libota.so\n");
    flush();
    sys_exit(ok ? 0 : 1);
    return 0;
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\n\tadd r0, r0, #4\n\tb run\n");
}
int run(char **argv)
{
    olen = 0;
    puts_("vendor libota.so integrity checks under qemu-arm (firmware code, unmodified; ARMv7 hard-float, uClibc)\n");
    return check(argv[1]);
}
