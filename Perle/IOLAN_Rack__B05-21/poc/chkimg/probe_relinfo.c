/* B05-21 (Perle IOLAN Rack v5.0.G4) - call the vendor's own firmware-image validator.
*
 * probe_relinfo.c: same program, but the two release-info values served by the interposed reinfo()
 * (byte 0 and int 0x234) are command-line arguments as well:
 *     probe board <hwBuildID> <rel[0]> <rel[0x234]> <fit.itb>...
 * Used to show that only the values of the vendor image's own description fields 3/4 are accepted.
 *
 * Freestanding ARM/Thumb program (no libc headers, no CRT) that links straight against the
 * vendor's /lib/libglobals.so from the firmware rootfs and calls the exact function
 * manage.cgi calls before it installs an uploaded image (manage.cgi 0x1a68e):
 *
 *   checkCodeImage(const char *path, int flag)          libglobals.so 0x3cb61
 *     -> fitFileCheck(path, 0, 0, &compat)              libglobals.so 0x544ad
 *        -> fitImageCheck(map, size, ..., &compat)      libglobals.so 0x54379
 *           -> helper 0x54192: fdt_check_header + MD5 of every /images/* data vs hash@1/value
 *
 * checkCodeImage() returns NULL when the vendor check accepts the image, otherwise an error
 * string ("The firmware image is incompatible with this product." / "." / ...).
 *
 * Device state.  On the device two inputs come from perleinit's SysV shared memory
 * (/tmp/pshm), which does not exist off-device:
 *   - reinfo()      (libglobals 0x42f49): release info of the *running* firmware. The device
 *                   here runs the vendor 5.0.G4 image; the values fitImageCheck() compares
 *                   with description fields 3/4 ("0xc", "0x0") are given below.
 *   - getBoardID()  (libglobals 0x39bd1): U-Boot variable "hwBuildID" of the board.
 * Both are provided by this harness (symbol interposition). They describe the *device*,
 * never the image under test; every image is judged by the same unmodified vendor code.
 *
 * usage:  chkimg file  <fit.itb>...            fitFileCheck(path,0,0,NULL): structure + MD5 only
 *         chkimg board <hwBuildID> <fit.itb>... checkCodeImage(path,1) for one board id
 *         chkimg sweep <fit.itb>...            checkCodeImage(path,1) for hwBuildID 0..255
 *         chkimg check <fit.itb>...            checkCodeImage(path,1) with the vendor's own
 *                                             getBoardID() (reads perleinit's shm, absent off-device)
 * build:  build.sh        run:  qemu-arm -L <rootfs> ./chkimg <mode> ...
 */
typedef unsigned long size_t;

extern const char *checkCodeImage(const char *path, int flag);
extern int fitFileCheck(const char *path, int a, int b, void *compat);
extern long write(int fd, const void *buf, size_t n);
extern void _exit(int code) __attribute__((noreturn));

int lab_hwbuildid = -1, lab_rel0 = 0, lab_rel234 = 0;

unsigned char getBoardID(unsigned char *out_vcard, unsigned char *out_hwbuild)
{
    if (out_vcard) *out_vcard = 0;
    if (out_hwbuild) *out_hwbuild = (unsigned char)lab_hwbuildid;
    return (unsigned char)lab_hwbuildid;
}

int reinfo(unsigned char *out, int count, int offset)
{
    /* release info reported by a device running the vendor 5.0.G4 image:
     *   byte 0     = 0x0c  (compared with description field 3, "0xc")
     *   int  0x234 = 0     (compared with description field 4, "0x0")
     * everything else is zero. */
    int i;
    for (i = 0; i < count; i++)
        out[i] = (unsigned char)(offset == 0x234 ? (lab_rel234 >> (8 * i)) : (offset + i == 0 ? lab_rel0 : 0));
    return count;
}

static size_t slen(const char *s) { size_t n = 0; while (s[n]) n++; return n; }
static void out(const char *s) { write(1, s, slen(s)); }
static void num(long v)
{
    char b[24];
    int i = sizeof(b);
    int neg = v < 0;
    unsigned long u = neg ? -(unsigned long)v : (unsigned long)v;
    b[--i] = 0;
    do { b[--i] = '0' + (u % 10); u /= 10; } while (u);
    if (neg) b[--i] = '-';
    out(b + i);
}
static long tonum(const char *s)
{
    long v = 0;
    while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0');
    return v;
}

static void verdict(const char *path, const char *what, const char *r)
{
    out(path);
    out(" -> ");
    out(what);
    if (r == 0) {
        out(" = NULL  [ACCEPTED by vendor check]\n");
    } else {
        out(" = \"");
        out(r);
        out("\"  [REJECTED]\n");
    }
}

int main(int argc, char **argv)
{
    int i, id;
    if (argc < 3) {
        out("usage: chkimg file|sweep|check <fit.itb>...  |  chkimg board <hwBuildID> <fit.itb>...\n");
        return 2;
    }
    if (argv[1][0] == 'b' && argv[1][1] == 'o') {          /* board <hwBuildID> <fit>... */
        if (argc < 4) return 2;
        lab_hwbuildid = (int)tonum(argv[2]);
        lab_rel0 = (int)tonum(argv[3]); lab_rel234 = (int)tonum(argv[4]);
        out("chkimg: device state = running vendor 5.0.G4, hwBuildID ");
        num(lab_hwbuildid);
        out(" rel[0]="), num(lab_rel0), out(" rel[0x234]="), num(lab_rel234);
        out("\n");
        for (i = 5; i < argc; i++)
            verdict(argv[i], "checkCodeImage", checkCodeImage(argv[i], 1));
    } else if (argv[1][0] == 's') {                        /* sweep: hwBuildID 0..255 */
        for (i = 2; i < argc; i++) {
            int acc = 0;
            out(argv[i]);
            out(" -> checkCodeImage over hwBuildID 0..255: accepted for");
            for (id = 0; id < 256; id++) {
                lab_hwbuildid = id;
                if (checkCodeImage(argv[i], 1) == 0) {
                    acc++;
                    out(" ");
                    num(id);
                }
            }
            out("  (");
            num(acc);
            out(" of 256 accepted)\n");
        }
    } else if (argv[1][0] == 'f') {                        /* file: no device state at all */
        for (i = 2; i < argc; i++) {
            int rc = fitFileCheck(argv[i], 0, 0, 0);
            out(argv[i]);
            out(" -> fitFileCheck = ");
            num(rc);
            out(rc == 0 ? "  [ACCEPTED]\n" : "  [REJECTED]\n");
        }
    } else {                                               /* check: vendor reinfo()/getBoardID() */
        for (i = 2; i < argc; i++)
            verdict(argv[i], "checkCodeImage", checkCodeImage(argv[i], 1));
    }
    return 0;
}

__asm__(
    ".syntax unified\n"
    ".thumb\n"
    ".global _start\n"
    ".type _start,%function\n"
    "_start:\n"
    "    pop {r0}\n"          /* argc */
    "    sub sp, #4\n"        /* keep SP 8-byte aligned (AAPCS; vendor libc uses VFP stack ops) */
    "    mov r1, sp\n"
    "    add r1, #4\n"        /* argv */
    "    bl main\n"
    "    bl _exit\n"
);
