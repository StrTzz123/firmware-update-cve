/* B16-15 PoC: run the vendor's COMPLETE update entry point on an image (qemu-arm, user mode).

   ota_file_upgrade_from_fp()  (libota.so thumb 0x5c90) is the routine behind the device's own upgrade paths
   (I10V imports it for Web UI / TR-069 / FDPS; the maintenance CGI calls the same four steps one by one):
       ota_isValidTypeHdr -> ota_flash_partition_get_table -> ota_ProgramBin -> ota_switchSides -> ota_setUpgraded

   Everything above is firmware code, unmodified, running on the firmware's own uClibc.  A QEMU VM has no
   SigmaStar NAND, so the parts of libota that touch physical flash are served by a small stand-in in this file:
     - ioctl()   : MEMGETINFO etc. answered for regular files bound onto /dev/mtdN (the "partitions")
     - oSystem() : the external "flash_eraseall -q /dev/mtdN" call is logged instead of executed
     - pwrite()  : logged, then performed on the file (raw syscall) - this is the flash write
   The env partition (/dev/mtd8, 0x20000 bytes) holds a synthetic U-Boot environment with the partition table;
   its layout was taken from libota's OtaRegister default map (see mkfake.py).  No CRC or parsing code of the
   image is reimplemented here.  Startup mirrors the firmware's own crt (CGI _start -> __uClibc_main).
   usage: ota_full <image.z>            run ota_file_upgrade_from_fp() on the image
          ota_full x map               dump libota's default partition map and the parsed partition table (debug aid)
 */
typedef unsigned int u32;
typedef unsigned char u8;
typedef unsigned long ulong;

extern void *__uClibc_main(int (*main)(int, char **, char **), int argc, char **argv,
                           void (*app_init)(void), void (*app_fini)(void), void (*rtld_fini)(void), void *stack_end);
extern void *fopen(const char *path, const char *mode);
extern int fclose(void *fp);
extern int printf(const char *fmt, ...);
extern int fflush(void *fp);
extern int fseek(void *fp, long off, int whence);
extern void exit(int code);
extern void *otaGetPartMap(int id);
extern int ota_flash_partition_get_table(void *tbl);
extern int ota_flash_partition_str_to_idx(void *tbl, const char *name);
extern int ota_file_upgrade_from_fp(void *fp, void (*errfn)(const char *fmt, ...));

static long sys(long nr, long a, long b, long c, long d, long e)
{
    register long r5 __asm__("r5") = 0;
    register long r7 __asm__("r7") = nr;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5) : "memory");
    return r0;
}
#define SYS_OPEN 5
#define SYS_CLOSE 6
#define SYS_LSEEK 19
#define SYS_PWRITE64 181          /* ARM EABI: fd, buf, count, pad (r3), offset_lo (r4), offset_hi (r5) */
#define MTD_NORFLASH 3
#define MEMGETINFO 0x80204d01u
#define MEMERASE 0x40084d02u
#define MEMGETBADBLOCK 0x40084d0bu
#define MEMSETBADBLOCK 0x40084d0cu

struct mtd_info_user { u32 type, flags, size, erasesize, writesize, oobsize, ecctype; u8 pad[12]; };

static const char *fname(int fd)
{
    static char n[16];
    int i = 0; n[i++] = 'f'; n[i++] = 'd'; n[i++] = '0' + fd; n[i] = 0;
    return n;
}

/* ---- flash stand-in: the only non-vendor functions on the path ---- */
int ioctl(int fd, ulong req, void *argp)
{
    if (req == MEMGETINFO) {
        struct mtd_info_user *m = (struct mtd_info_user *)argp;
        long sz = sys(SYS_LSEEK, fd, 0, 2 /*SEEK_END*/, 0, 0);
        sys(SYS_LSEEK, fd, 0, 0 /*SEEK_SET*/, 0, 0);
        for (int i = 0; i < (int)sizeof(*m); i++) ((u8 *)m)[i] = 0;
        m->type = MTD_NORFLASH; m->flags = 0; m->size = (u32)sz; m->erasesize = 0x10000; m->writesize = 1;
        printf("  [shim] ioctl(fd=%s, MEMGETINFO) -> type=%u size=0x%x erasesize=0x%x\n", fname(fd), m->type, m->size, m->erasesize);
        return 0;
    }
    if (req == MEMGETBADBLOCK) { *(int *)argp = 0; return 0; }
    if (req == MEMSETBADBLOCK) { return 0; }
    printf("  [shim] ioctl(fd=%s, req=0x%08lx) -> 0%s\n", fname(fd), req, req == MEMERASE ? " (MEMERASE)" : "");
    return 0;
}

int oSystem(const char *cmd)
{
    printf("  [shim] oSystem(\"%s\") -> 0 (erase command not executed in the stand-in)\n", cmd);
    return 0;
}

int pwrite(int fd, const void *buf, ulong n, long off)
{
    long r = sys(SYS_PWRITE64, fd, (long)buf, n, 0, off);
    printf("  [shim] pwrite(fd=%s, 0x%lx bytes @ 0x%08lx) -> %ld\n", fname(fd), n, off, r);
    return (int)r;
}

int open(const char *path, int flags, ...)
{
    long r = sys(SYS_OPEN, (long)path, flags, 0, 0, 0);
    printf("  [shim] open(\"%s\", 0x%x) -> fd %d\n", path, flags, (int)r);
    return (int)r;
}
/* ------------------------------------------------------------------------- */

static void errfn(const char *fmt, ...)
{
    printf("  [ota error] %s", fmt);       /* format strings of the failures carry no arguments except the header CRC */
}

int main(int argc, char **argv, char **envp)
{
    void *fp;
    int r;
    printf("vendor ota_file_upgrade_from_fp() on %s (libota.so unmodified, uClibc %d-bit)\n", argv[1], (int)sizeof(void *) * 8);
    if (argc > 2 && argv[2][0] == 'm') {            /* dump libota's default partition map (OtaRegister, as used by the CGI process) */
        int i;
        for (i = 0; i <= 10; i++) {
            u32 *e = (u32 *)otaGetPartMap(i);
            printf("map id=%-2d : %s\n", i, e ? "" : "(no entry)");
            if (!e) continue;
            printf("            id=%u type=%u name=\"%s\"  words[12..18]=%u %u %u %u %u %u\n", e[0], e[1], (char *)e + 8, e[12], e[13], e[14], e[15], e[16], e[17]);
        }
        {
            static unsigned char tbl[0x290];
            static const char *probe[] = {"kernel", "kernel0", "kernel1", "rootfs1", "customer1", "nvrservice1", "ENV", "UBOOT0", "BOOT1", "PM", "usrdata"};
            int r = ota_flash_partition_get_table(tbl);
            printf("ota_flash_partition_get_table() -> %d\n", r);
            for (i = 0; i < 20; i++) {
                unsigned char *e = tbl + 4 + 32 * i; int k;
                if (!e[0] && !e[28] && !e[29] && !e[30] && !e[31]) continue;
                printf("  %2d: '", i);
                for (k = 0; k < 28; k++) printf("%c", e[k] >= 32 && e[k] < 127 ? e[k] : '.');
                printf("' %02x%02x%02x%02x\n", e[28], e[29], e[30], e[31]);
            }
            for (i = 0; i < (int)(sizeof probe / sizeof *probe); i++)
                printf("  str_to_idx(\"%s\") = %d\n", probe[i], ota_flash_partition_str_to_idx(tbl, probe[i]));
        }
        return 0;
    }
    fp = fopen(argv[1], "rb");
    if (!fp) { printf("cannot open image\n"); return 2; }
    fseek(fp, 0x60, 0);              /* callers hand over the stream positioned at the TypeHdr (CGI: after 0x60 header bytes) */
    r = ota_file_upgrade_from_fp(fp, errfn);
    printf("\n[host] ota_file_upgrade_from_fp() returned %d\n", r);
    fflush(0);
    return r == 0 ? 0 : 1;
}

/* crt: same sequence as the firmware's own _start (ota-upgrade-cgi 0x10b88) */
__attribute__((naked)) void _start(void)
{
    __asm__ volatile(
        "mov r11, #0\n\t"
        "mov lr, #0\n\t"
        "ldr r1, [sp], #4\n\t"     /* argc */
        "sub sp, #8\n\t"
        "str r0, [sp]\n\t"         /* rtld_fini (r0 at process entry) */
        "str r1, [sp, #4]\n\t"     /* argc   */
        "mov r0, sp\n\t"
        "b run\n\t");
}
void run(long *p)
{
    char **argv = (char **)(p + 2);
    __uClibc_main(main, (int)p[1], argv, 0, 0, (void (*)(void))p[0], argv);
    exit(127);
}
