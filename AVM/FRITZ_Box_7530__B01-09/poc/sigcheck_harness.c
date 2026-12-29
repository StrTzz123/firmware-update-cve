/* B01-09 (AVM FRITZ!Box 7530 / FRITZ!OS 08.26) - call the vendor's own firmware-signature
 * verifier from the firmware's libfwupdate.so under qemu-arm (user mode).
 *
 *   void signature_set_crc(const char *hex32);   libfwupdate.so @0x522c
 *   int  signature_check(const char *sigfile);   libfwupdate.so @0x52d0  (1 = valid, 0 = rejected)
 *
 * It does exactly what usr/bin/fwupdate does between 0x3ff0 and 0x48c8: hand the
 * `sigcrc=` hex string produced by fwstream to signature_set_crc(), then call
 * signature_check("<unpack>/var/signature").  No vendor code is modified; the library is
 * loaded unmodified from the extracted rootfs together with the device key files
 * /etc/avm_firmware_public_key1..3.
 *
 * argv[1] = 32 hex chars (fwstream sigcrc) or "-" to leave the digest untouched
 * argv[2] = guest path of the 128-byte signature file
 * exit    = 0 verified, 1 rejected
 */
typedef unsigned int u32;
typedef unsigned char u8;

extern void signature_set_crc(const char *hex);
extern int signature_check(const char *sigfile);

static long sys3(long n, long a, long b, long c)
{
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r7 __asm__("r7") = n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}

static u32 slen(const char *s)
{
    u32 n = 0;
    while (s[n])
        n++;
    return n;
}

static void out(const char *s)
{
    sys3(4, 1, (long)s, slen(s));
}

static void outhex(u32 v)
{
    char b[9];
    int i;
    for (i = 0; i < 8; i++) {
        int d = (v >> (28 - 4 * i)) & 15;
        b[i] = d < 10 ? '0' + d : 'a' + d - 10;
    }
    b[8] = 0;
    out(b);
}

void cmain(u32 *sp)
{
    u32 argc = sp[0];
    char **argv = (char **)(sp + 1);
    /* the 16-byte digest that signature_check passes to ac_check_signature:
       libfwupdate.so + 0x8350, addressed relative to signature_check (+0x52d0) */
    const u8 *digest = (const u8 *)((const char *)&signature_check - 0x52d0 + 0x8350);
    char hex[64];
    int i, r;

    if (argc < 3) {
        out("usage: sigcheck_harness <sigcrc-hex|-> <signature-file>\n");
        sys3(1, 2, 0, 0);
    }
    if (argv[1][0] != '-')
        signature_set_crc(argv[1]);
    for (i = 0; i < 16; i++) {
        int hi = digest[i] >> 4, lo = digest[i] & 15;
        hex[2 * i] = hi < 10 ? '0' + hi : 'a' + hi - 10;
        hex[2 * i + 1] = lo < 10 ? '0' + lo : 'a' + lo - 10;
    }
    hex[32] = 0;
    out("signature_set_crc(\"");
    out(argv[1]);
    out("\")  -> digest in effect = ");
    out(hex);
    out("\n");
    r = signature_check(argv[2]);
    out("signature_check(\"");
    out(argv[2]);
    out("\") = ");
    outhex((u32)r);
    out(r ? "  [SIGNATURE VALID]\n" : "  [SIGNATURE REJECTED]\n");
    sys3(1, r ? 0 : 1, 0, 0);
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("mov r0, sp\n\tb cmain\n");
}
