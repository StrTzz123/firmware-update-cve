/*
 * B16-23 PoC harness: run the vendor's own firmware image verifier, unmodified.
 *
 * Build as a dependency-free mipsel shared object and LD_PRELOAD it into the
 * firmware's own /usr/bin/switch_app (MIPS32r2 LE, glibc, non-PIE).  The
 * constructor below executes after the dynamic loader has mapped and relocated
 * switch_app and all of its vendor libraries but before switch_app's main(),
 * so every internal/exported function of the real binary is callable by its
 * fixed address.  The binary itself is not patched.
 *
 *   firmware_check(image, len)            @ 0x0062d720  (dynsym)
 *   mscc_vimage_validate(img, sig, len)   @ 0x00631284  (dynsym)
 *   mscc_vimage_stage2_check_tlv(t, len)  @ 0x00632860  (dynsym)
 *
 * Return conventions (from the disassembly and observed at run time):
 *   firmware_check()                 mesa_rc: 0 = accepted, 0xFFE3xxxx = error
 *   mscc_vimage_validate()           BOOL: 1 = signature valid, 0 = invalid
 *   mscc_vimage_stage2_check_tlv()   BOOL: 1 = TLV valid, 0 = invalid
 * Exit status: 42 = vendor firmware_check() accepted the image, 43 = rejected.
 * No libc is linked: raw Linux o32 syscalls only.
 */
typedef unsigned int u32;
typedef unsigned char u8;

#define SYS_EXIT_GROUP 4246
#define SYS_OPEN 4005
#define SYS_READ 4003
#define SYS_WRITE 4004
#define SYS_CLOSE 4006

static u8 image[24u << 20] __attribute__((aligned(16))); /* .bss of this object: 24 MiB for the .mfi buffer (MIPS o32: the vendor code does plain aligned word loads, so the buffer must be aligned; qemu-user does not emulate the kernel unaligned-access fixup) */

static long sys3(long n, long a, long b, long c)
{
    register long v0 asm("$2") = n;
    register long a0 asm("$4") = a;
    register long a1 asm("$5") = b;
    register long a2 asm("$6") = c;
    register long a3 asm("$7");
    asm volatile("syscall"
                 : "+r"(v0), "+r"(a0), "+r"(a1), "+r"(a2), "=r"(a3)
                 :
                 : "memory", "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14",
                   "$15", "$24", "$25", "$31");
    if (a3 != 0) {
        return -v0;
    }
    return v0;
}

static void out(const char *s)
{
    long n = 0;
    while (s[n]) {
        n++;
    }
    sys3(SYS_WRITE, 2, (long)s, n);
}

static void outhex(u32 v)
{
    char b[11];
    int i;
    b[0] = '0';
    b[1] = 'x';
    for (i = 0; i < 8; i++) {
        int d = (v >> (28 - 4 * i)) & 0xf;
        b[2 + i] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
    b[10] = 0;
    out(b);
}

static void outdec(u32 v)
{
    char b[12];
    int i = 11;
    b[i] = 0;
    do {
        b[--i] = (char)('0' + v % 10);
        v /= 10;
    } while (v);
    out(&b[i]);
}

typedef int (*fw_check_t)(const u8 *, u32);
typedef int (*vimage_validate_t)(const u8 *, const u8 *, u32);
typedef int (*stage2_check_t)(const u8 *, u32);

__attribute__((constructor)) static void b16_run_vendor_fwcheck(void)
{
    long fd, n, total = 0;
    u32 len, sig_off = 0, sig_len = 0, signed_end;
    int rc, accepted;
    const u8 *p;

    out("[B16-HARNESS] image: " IMG_PATH "\n");
    fd = sys3(SYS_OPEN, (long)IMG_PATH, 0 /* O_RDONLY */, 0);
    if (fd < 0) {
        out("[B16-HARNESS] open failed: ");
        outhex((u32)fd);
        out("\n");
        sys3(SYS_EXIT_GROUP, 44, 0, 0);
    }
    for (;;) {
        n = sys3(SYS_READ, fd, (long)(image + total), 1 << 20);
        if (n <= 0) {
            break;
        }
        total += n;
    }
    sys3(SYS_CLOSE, fd, 0, 0);
    len = (u32)total;
    out("[B16-HARNESS] loaded ");
    outdec(len);
    out(" bytes; header sig_type@0x58=");
    outdec(*(u32 *)(image + 0x58));
    signed_end = *(u32 *)(image + 0x10);
    out(" signed_end=");
    outhex(signed_end);
    /* signature TLV = first TLV of the chain at 0x5c (type, len, size) */
    if (*(u32 *)(image + 0x5c) == 1) {
        sig_off = 0x5c + 12;
        sig_len = *(u32 *)(image + 0x64);
    }
    out(" sig@");
    outhex(sig_off);
    out(" sig_len=");
    outdec(sig_len);
    out(" buffer=");
    outhex((u32)image);
    out(" stage2=");
    outhex((u32)(image + signed_end));
    out("\n");

    /* 1) the real gate used by Web upload / CLI upgrade / boot self-check */
    rc = ((fw_check_t)0x0062d720)(image, len);
    out("[B16-HARNESS] firmware_check(image, len)  -> rc=");
    outhex((u32)rc);
    out(rc == 0 ? "  (ACCEPTED)\n" : "  (REJECTED)\n");
    accepted = (rc == 0);

    /* 2) the primitive that validates the kernel/TLV region (sig type is read
     *    from image+0x58 by the vendor code itself) */
    rc = ((vimage_validate_t)0x00631284)(image, image + sig_off, sig_len);
    out("[B16-HARNESS] mscc_vimage_validate(...)     -> rc=");
    outhex((u32)rc);
    out(rc != 0 ? "  (VALID)\n" : "  (INVALID)\n");

    /* 3) walk the stage2 TLV chain exactly as firmware_check() does */
    p = image + signed_end;
    while (len - (u32)(p - image) >= 0x15) {
        u32 tlen = *(const u32 *)(p + 8);
        out("[B16-HARNESS] stage2 TLV @");
        outhex((u32)(p - image));
        out(" type@+0x10=");
        outdec(*(const u32 *)(p + 0x10));
        rc = ((stage2_check_t)0x00632860)(p, len - (u32)(p - image));
        out(" mscc_vimage_stage2_check_tlv -> rc=");
        outhex((u32)rc);
        out(rc != 0 ? "  (VALID)\n" : "  (INVALID)\n");
        if (rc == 0 || tlen == 0) {
            break;
        }
        p += tlen;
    }
    sys3(SYS_EXIT_GROUP, accepted ? 42 : 43, 0, 0);
}
