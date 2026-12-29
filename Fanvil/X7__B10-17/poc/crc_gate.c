/* crc_gate.c - run the vendor libota.so CRC gates on firmware images (freestanding, no libc).
 *
 * The harness only opens the image and copies it to memory; every check is a function of the
 * firmware's own libota.so (sha256 75b09d86...):
 *   ota_ntoh_AppHdr  + ota_CrcAppHdr   == what ota_ProgramApp() does right after fread(148)
 *   bcm_crc32_noinv                     == what ota_ProgramImage() runs over every written buffer
 *   ota_isValidAppCrcs                  == the final gate of ota_ProgramApp() (0x4f98)
 *
 * build: clang --target=armv7-linux-gnueabihf -fuse-ld=lld -marm -nostdlib -fno-stack-protector \
 *        -fno-builtin -Wl,--hash-style=sysv -Wl,-z,norelro -Wl,--dynamic-linker=/lib/ld-linux.so.3 \
 *        crc_gate.c -o crc_gate -L<rootfs>/lib -lota
 * run:   qemu-arm -L <rootfs> ./crc_gate <image.z> [<image.z> ...]
 */
typedef unsigned int u32;
typedef unsigned char u8;

extern u32 ota_ntoh_AppHdr(void *hdr);
extern u32 ota_CrcAppHdr(const void *hdr);
extern u32 bcm_crc32_noinv(u32 crc, const void *buf, u32 len);
extern int ota_isValidAppCrcs(const void *hdr, u32 kcrc, u32 fcrc, void (*errfn)(const char *, ...));

static long sysc(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

static void out(const char *s)
{
    long n = 0;
    while (s[n])
        n++;
    sysc(4, 1, (long)s, n);
}

static void outhex(u32 v)
{
    char b[11] = "0x00000000";
    for (int i = 9; i >= 2; i--) {
        int d = v & 15;
        b[i] = d < 10 ? '0' + d : 'a' + d - 10;
        v >>= 4;
    }
    out(b);
}

static u32 be32(const u8 *p)
{
    return (u32)p[0] << 24 | (u32)p[1] << 16 | (u32)p[2] << 8 | p[3];
}

/* stand-in for the CGI's error callback: prints exactly what libota passes to it */
static void errfn(const char *fmt, ...)
{
    __builtin_va_list ap;
    __builtin_va_start(ap, fmt);
    out("      libota> ");
    for (const char *p = fmt; *p; p++) {
        if (p[0] == '%' && (p[1] == 'x' || (p[1] == '0' && p[2] == '8' && p[3] == 'x'))) {
            char b[11] = "0x00000000";
            u32 v = __builtin_va_arg(ap, u32);
            for (int i = 9; i >= 2; i--) {          /* "%08x": 8 digits, as printf would print them */
                b[i] = (v & 15) < 10 ? '0' + (v & 15) : 'a' + (v & 15) - 10;
                v >>= 4;
            }
            out(p[1] == 'x' ? b : b + 2);
            p += p[1] == 'x' ? 1 : 3;
        } else if (p[0] == '%' && p[1] == '%') {
            out("%");
            p++;
        } else {
            char c[2] = {*p, 0};
            out(c);
        }
    }
    __builtin_va_end(ap);
    out("\n");
}

static u8 img[80 * 1024 * 1024];

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\nb cmain");
}

void cmain(u32 *sp)
{
    long ac = sp[0];
    char **av = (char **)(sp + 1);
    static const char magic[4] = {0x7d, (char)0x9f, (char)0x80, 0x01};
    for (int i = 1; i < ac; i++) {
        long fd = sysc(5, (long)av[i], 0, 0);            /* open */
        long len = fd < 0 ? -1 : sysc(3, fd, (long)img, sizeof img);   /* read */
        if (fd >= 0)
            sysc(6, fd, 0, 0);                            /* close */
        out("== ");
        out(av[i]);
        if (len < 0x160) {
            out(": cannot read\n");
            continue;
        }
        long b = (img[0x60] == magic[0] && img[0x61] == magic[1]) ? 0x60 : 0;
        u8 *h = img + b + 12;
        u32 ksize = be32(h + 4), fsize = be32(h + 12);
        out(b ? " (wrapped .z)\n" : " (inner image)\n");
        ota_ntoh_AppHdr(h);                               /* vendor: header to host order */
        u32 c = ota_CrcAppHdr(h), stored = *(u32 *)(h + 0x90);
        out("   ota_CrcAppHdr = ");
        outhex(c);
        out("  header field +0x90 = ");
        outhex(stored);
        out(c == stored ? "  -> header accepted\n" : "  -> header REJECTED\n");
        u32 k = bcm_crc32_noinv(0xffffffff, img + b + 0xa0, ksize);
        u32 f = bcm_crc32_noinv(0xffffffff, img + b + 0xa0 + ksize, fsize);
        out("   bcm_crc32_noinv(kernel) = ");
        outhex(k);
        out("  bcm_crc32_noinv(rootfs) = ");
        outhex(f);
        out("\n   ota_isValidAppCrcs -> ");
        int r = ota_isValidAppCrcs(h, k, f, errfn);
        out(r ? "1 (payload accepted)\n" : "0 (payload rejected)\n");
    }
    sysc(1, 0, 0, 0);
}
