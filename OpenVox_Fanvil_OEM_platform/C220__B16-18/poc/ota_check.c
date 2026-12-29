/* B16-18 PoC: run the vendor's own /lib/libota.so update code on an OpenVox C220 '.z' package
 * (qemu-arm, user mode, inside a jail with a private /tmp).  The firmware's ARMv7/uClibc build is
 * unmodified and the harness contains no CRC or verification logic of its own.
 *
 * Part 1 ("mirror" lines) shows the individual values: each CRC is computed by a call into the
 *   firmware's /lib/libota.so (sha256 76a1f345...), in the order the vendor code checks them:
 *     ota_isValidTypeHdr       (Thumb 0x2620): magic 0x7d9f8001, ota_CrcTypeHdr(hdr) == hdr->crc, type == 0
 *     ota_nf_ProgramBin_to_ram (Thumb 0x2d00, static): ota_ntoh_BinHdr -> ota_CrcBinHdr(hdr) == hdr[+0x110]
 *     per entry (0x2eac..0x2f22): ota_crc32_noinv(0xffffffff, payload) == entry.crc
 * Part 2 ("[real]" lines) is the real entry point used by XGUI and ota-upgrade-cgi, the exported
 *   ota_file_upgrade_from_fp(FILE *fp, FILE *log, int fileLen) (Thumb 0x3600).  It performs the whole
 *   update on its own: header checks, staging of every image under /tmp/<partition>, the burning
 *   script /tmp/partition_burning.sh and the success marker /tmp/ota_download_success.  Its progress
 *   and error messages go to stdout.
 * Freestanding except for libota/libc: I/O uses raw EABI syscalls, output is formatted by hand.
 */
typedef unsigned int u32;
typedef unsigned char u8;

extern void ota_ntoh_TypeHdr(void *hdr);                        /* libota 0x3ccd */
extern u32  ota_CrcTypeHdr(const void *hdr);                    /* libota 0x3a71 */
extern void ota_ntoh_BinHdr(void *hdr);                         /* libota 0x3d4d */
extern u32  ota_CrcBinHdr(const void *hdr);                     /* libota 0x3a8f */
extern u32  ota_crc32_noinv(u32 crc, const void *buf, u32 len); /* libota 0x3a1d */
extern int  ota_file_upgrade_from_fp(void *fp, void *log, int fileLen); /* libota 0x3600 */
extern void *fopen(const char *path, const char *mode);
extern int   fclose(void *fp);
extern unsigned fread(void *buf, unsigned size, unsigned n, void *fp);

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
#define sys_close(f)      sys3(6,  (long)(f), 0, 0)
#define sys_exit(c)       sys3(1,  (long)(c), 0, 0)

static u8 buf[0x4000] __attribute__((aligned(8)));
static u8 bh[0x114] __attribute__((aligned(8)));      /* BinHdr: 12 x {crc32,size,id}, date, crc @+0x110 */
static char out[16384];
static int olen;
static void puts_(const char *s) { while ((out[olen++] = *s++)) {} olen--; }
static void putx(u32 v)
{
    static const char h[] = "0123456789abcdef";
    int i; puts_("0x");
    for (i = 28; i >= 0; i -= 4) out[olen++] = h[(v >> i) & 15];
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

static int mirror(const char *path, int fd)
{
    int i, ok = 1;
    u8 th[12] __attribute__((aligned(8)));
    u32 *T = (u32 *)th, *B = (u32 *)bh, c, off;
    (void)path;
    if (read_exact(fd, th, 12)) return 3;
    ota_ntoh_TypeHdr(th);                               /* --- ota_isValidTypeHdr, 0x26fc..0x2728 --- */
    puts_("TypeHdr   magic="); putx(T[0]); puts_(" type="); putx(T[1]);
    puts_(" crc(stored)="); putx(T[2]); c = ota_CrcTypeHdr(th);
    puts_(" crc(ota_CrcTypeHdr)="); putx(c);
    if (T[0] != 0x7d9f8001u) { puts_("  => REJECT (magic)\n"); return 1; }
    if (c != T[2])           { puts_("  => REJECT (TypeHdr crc)\n"); return 1; }
    if (T[1] != 0)           { puts_("  => REJECT (type != 0)\n"); return 1; }
    puts_("  => accepted\n");

    if (read_exact(fd, bh, 0x114)) return 3;
    ota_ntoh_BinHdr(bh);                                /* --- ota_nf_ProgramBin_to_ram, 0x2d72..0x2d92 --- */
    c = ota_CrcBinHdr(bh);
    puts_("BinHdr    crc(ota_CrcBinHdr)="); putx(c); puts_(" crc(stored @+0x110)="); putx(B[0x110 / 4]);
    if (c != B[0x110 / 4]) { puts_("  => REJECT (APP file header bad crc)\n"); return 1; }
    puts_("  => accepted\n");
    for (i = 0; i < 12; i++) {                          /* --- per-entry check, 0x2eac..0x2f22 --- */
        u32 ref = B[3 * i], size = B[3 * i + 1], id = B[3 * i + 2], crc = 0xffffffffu, left = size;
        if (!size) break;                               /* terminator {0xffffffff, 0, 12} */
        off = (u32)0x180;
        {   int k; for (k = 0; k < i; k++) off += B[3 * k + 1]; }
        while (left) {
            u32 n = left > sizeof buf ? sizeof buf : left;
            if (read_exact(fd, buf, n)) { puts_("short read\n"); flush(); sys_exit(3); }
            crc = ota_crc32_noinv(crc, buf, n);
            left -= n;
        }
        puts_("entry id="); putd(id); puts_(" @"); putx(off); puts_(" size="); putx(size);
        puts_(" crc32_noinv(payload)="); putx(crc); puts_(" crc(stored)="); putx(ref);
        if (crc != ref) { puts_("  => REJECT (payload crc mismatch)\n"); ok = 0; break; }
        puts_("  => accepted\n");
    }
    return ok ? 0 : 1;
}

static void puti(int v) { if (v < 0) { out[olen++] = '-'; putd((u32)-v); } else putd((u32)v); }

static void real(const char *path, u32 size)
{
    void *fp = fopen(path, "r");
    int r;
    if (!fp) { puts_("[real]   fopen failed\n"); return; }
    fread(buf, 1, 0x60, fp);                            /* outer header consumed by the caller (XGUI / ota-upgrade-cgi) */
    puts_("[real]   ota_file_upgrade_from_fp(FILE* at offset 0x60, NULL, fileLen="); putd(size);
    puts_(")   <- messages printed by the vendor code follow:\n");
    flush();
    /* same arguments as XGUI (Thumb 0x25485c) and ota-upgrade-cgi (Thumb 0x11ab0): (FILE*, NULL, length) */
    r = ota_file_upgrade_from_fp(fp, 0, (int)size);
    puts_("[real]   return value: "); puti(r); puts_(" (0 = success, -1 = rejected/failed)\n");
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\n\tadd r0, r0, #4\n\tb run\n");
}
int run(char **argv)
{
    int rc, n;
    olen = 0;
    puts_("vendor libota.so update code (unmodified firmware, ARMv7 EABI5 / uClibc 1.0.31) under qemu-arm\n");
    for (n = 1; argv[n]; n++) {
        int fd; long r; u32 size = 0;
        fd = (int)sys_open(argv[n], 0);
        puts_("file   : "); puts_(argv[n]); puts_("\n");
        if (fd < 0) { puts_("open failed\n"); flush(); sys_exit(3); }
        if (read_exact(fd, buf, 0x60)) sys_exit(3);      /* magic + packet header + "BINN=" header (checked by XGUI / ota-upgrade-cgi) */
        while ((r = sys_read(fd, buf, sizeof buf)) > 0) size += (u32)r;
        sys_close(fd);
        fd = (int)sys_open(argv[n], 0);
        if (read_exact(fd, buf, 0x60)) sys_exit(3);
        rc = mirror(argv[n], fd);
        sys_close(fd);
        if (rc == 3) { puts_("harness error\n"); flush(); sys_exit(3); }
        if (rc == 1) puts_("RESULT : some CRC32 fields do not match the package content\n\n");
        else puts_("RESULT : every CRC32 field matches (nothing but CRC32 is checked)\n\n");
        flush();
        real(argv[n], size);
        puts_("\n");
        flush();
    }
    sys_exit(0);
    return 0;
}
