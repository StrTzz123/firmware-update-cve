/* lab_hook.so - LD_PRELOAD constructor used ONLY inside the emulated guest.
 *
 * It calls the vendor's own update code inside appmain and exits before the GUI
 * main() starts, because the GUI needs the splicer's /dev/plat*, /dev/fb0, /dev/event0
 * devices that QEMU does not model.  The vendor binary is not patched: it is the
 * appmain from the firmware package, executed by its own /lib/ld-linux.so.3 (glibc
 * 2.5) from the firmware's initramfs.
 *
 * default : CreateUpdateFile()            @0x739fc  (called by btnConfirm_Click at 0x71e00)
 * "install" in argv additionally performs the copy stage exactly as btnConfirm_Click does:
 *           msystem("killall usbkey linuxcom")          @0x72164
 *           msystem("cp -f /tmp/appmain /mnt/")         @0x7217c   + sync(); sync();
 *           CopyFile("/tmp/boot.bin",    "/mnt/boot.bin")           @0x721b4
 *           CopyFile("/tmp/image.bin",   "/mnt/image.bin")          @0x721e0
 *           CopyFile("/tmp/Default.par", "/mnt/usr/Default.par")    @0x7220c
 *           CopyFile("/tmp/f9chip.bin",  "/mnt/f9chip.bin")         @0x72350
 *           CopyFile("/tmp/linuxcom",    "/mnt/linuxcom")           @0x7237c
 *           msystem("unzip -o /mnt/res.zip -d /mnt")    @0x72390   + sync(); sync();
 *           (ReadDefault()/FormatDefaultParameterEx() at 0x7222c/0x72244 are skipped by
 *            the lab: they re-format device calibration parameters on the hardware)
 *           reboot(RB_AUTOBOOT) at 0x7295c is not called by the lab.
 *
 * Build (ARMv5 soft-float, no guest sysroot):
 *   clang --target=arm-linux-gnueabi -march=armv5te -mfloat-abi=soft -fPIC -nostdlib \
 *         -shared -fuse-ld=lld -Wl,--hash-style=sysv -fno-stack-protector -fno-builtin \
 *         -o lab_hook.so lab_hook.c
 */
typedef unsigned long usize;
extern int  open(const char *, int, ...);
extern long read(int, void *, usize);
extern int  write(int, const void *, usize);
extern int  close(int);
extern int  readlink(const char *, char *, usize);
extern int  fflush(void *);
extern void _exit(int);
extern int  sync(void);

#define CREATE_UPDATE_FILE ((int (*)(void))0x739fcu)                 /* appmain: CreateUpdateFile */
#define COPY_FILE           ((int (*)(const char *, const char *))0x9760u)  /* appmain: CopyFile     */
#define MSYSTEM             ((int (*)(const char *))0x99fcu)         /* appmain: msystem (system() wrapper) */
#define STR_CREATE_APPMAIN  ((const char *)0x2cd8e0u)                /* appmain: literal "create appmain" */

static usize slen(const char *s) { usize n = 0; while (s[n]) n++; return n; }
static void out(const char *s) { write(2, s, slen(s)); }
static void outn(const char *s, usize n) { write(2, s, n); }
static void outdec(long v)
{
    char b[12]; int i = 11;
    b[i] = 0;
    if (v < 0) { out("-"); v = -v; }
    if (v == 0) { out("0"); return; }
    while (v && i > 0) { b[--i] = '0' + (v % 10); v /= 10; }
    out(&b[i]);
}
static int cmdline_has(const char *needle)
{
    char b[512]; int fd, n; usize i, L = slen(needle);
    fd = open("/proc/self/cmdline", 0);
    if (fd < 0) return 0;
    n = (int)read(fd, b, sizeof b - 1);
    close(fd);
    if (n <= 0) return 0;
    for (i = 0; i + L <= (usize)n; i++)
        if (b[i] == needle[0] && slen(&b[i]) >= L) {
            usize j; for (j = 1; j < L; j++) if (b[i + j] != needle[j]) break;
            if (j == L) return 1;
        }
    return 0;
}
static int copy(const char *src, const char *dst)
{
    int r = COPY_FILE(src, dst);
    out("[lab-hook] CopyFile(\""); out(src); out("\", \""); out(dst); out("\") -> ");
    outdec(r); out("\n");
    return r;
}
static int cmd(const char *c)
{
    int r = MSYSTEM(c);
    out("[lab-hook] msystem(\""); out(c); out("\") -> "); outdec(r); out("\n");
    return r;
}

__attribute__((constructor)) static void lab_hook(void)
{
    char exe[128];
    int fd, n, r, install = cmdline_has("install"); (void)fd;

    out("[lab-hook] loaded into ");
    n = (int)readlink("/proc/self/exe", exe, sizeof exe - 1);
    if (n > 0) outn(exe, n);
    out(install ? "  [mode=install]\n" : "  [mode=parse]\n");
    out("[lab-hook] literal at 0x2cd8e0: \"");
    out(STR_CREATE_APPMAIN);
    out("\"\n");

    out("[lab-hook] ---- vendor output of CreateUpdateFile() @0x739fc ----\n");
    fflush(0);
    r = CREATE_UPDATE_FILE();
    fflush(0);
    out("[lab-hook] ---------------------------------------------------\n");
    out("[lab-hook] CreateUpdateFile() returned ");
    outdec(r);
    out("\n");

    if (install && r == 1) {
        out("[lab-hook] ---- copy stage: vendor CopyFile()/msystem() as in btnConfirm_Click ----\n");
        fflush(0);
        cmd("killall usbkey linuxcom");                 /* 0x72164 */
        cmd("cp -f /tmp/appmain /mnt/");                /* 0x7217c */
        sync(); sync();                                 /* 0x72190 */
        copy("/tmp/boot.bin", "/mnt/boot.bin");         /* 0x721b4 */
        copy("/tmp/image.bin", "/mnt/image.bin");       /* 0x721e0 */
        copy("/tmp/Default.par", "/mnt/usr/Default.par");/* 0x7220c */
        copy("/tmp/f9chip.bin", "/mnt/f9chip.bin");     /* 0x72350 */
        copy("/tmp/linuxcom", "/mnt/linuxcom");         /* 0x7237c */
        cmd("unzip -o /mnt/res.zip -d /mnt");           /* 0x72390 */
        fflush(0);
        sync(); sync();
        out("[lab-hook] ---------------------------------------------------\n");
    }
    _exit(r == 1 ? 42 : 43);
}
