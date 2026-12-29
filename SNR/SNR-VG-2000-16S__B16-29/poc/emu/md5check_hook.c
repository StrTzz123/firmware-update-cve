/* md5check_hook.c — LD_PRELOAD constructor driver for the B16-29 qemu-user test (Level 2).
 *
 * Runs the decision logic of the vendor's stage-2 MD5 gate, load_file_upgrade_md5_check()
 * (firmware 0x1462f8), with the vendor's own helper functions:
 *
 *   0x146394  expected = aos_cfg_get_param_param(xml, "provision/product/package", name, "md5")
 *   0x1463d0  computed = load_get_file_md5(path)   -> aos_get_calc_hash_str(buf, size + 1, ..)
 *   0x146410  equal    = aos_stricmp(expected, computed) == 0     -> return 4 (accept) / 3 (damaged)
 *
 * The vendor wrapper load_get_file_md5() itself could not be driven under qemu-user: its reader
 * (aos_cfg_read_file2ram -> aos_full_read, self-pipe + SIGUSR1 alarm) dies with SIGSEGV outside the
 * initialised application. So the harness reads the file (size bytes + one NUL, as the wrapper does
 * before hashing size + 1 bytes) and calls the three vendor functions above exactly as the gate
 * does; the verdict line prints the gate's return value for that comparison.
 * Addresses come from .dynsym of the vendor firmware (ET_EXEC, Thumb code, bit 0 set here).
 * Environment: POC_DIR, POC_XML, POC_FILES (';' separated names), POC_TAG.
 * Freestanding shared object (no libc headers / startup files); libc symbols resolve at load time.
 */
typedef struct _IO_FILE FILE;
extern FILE *fopen(const char *path, const char *mode);
extern int printf(const char *fmt, ...);
extern char *getenv(const char *name);
extern void _exit(int status);
extern int fflush(void *stream);
extern int open(const char *path, int flags);
extern long read(int fd, void *buf, unsigned n);
extern long lseek(int fd, long offset, int whence);
extern int close(int fd);
extern void *malloc(unsigned n);

typedef void *(*mxml_load_t)(void *parent, FILE *fp, void *cb);
typedef const char *(*attr_t)(void *xml, const char *path, const char *name, const char *attr);
typedef int (*hash_t)(const void *data, int len, char *out, int outlen);
typedef int (*stricmp_t)(const char *a, const char *b);

#define F_MXML_LOAD_FILE 0x48a069ul
#define F_CFG_GET_PARAM  0x13d2d5ul   /* aos_cfg_get_param_param */
#define F_CALC_HASH_STR  0x136531ul   /* aos_get_calc_hash_str    */
#define F_STRICMP        0x1326fdul   /* aos_stricmp              */

static char *app(char *d, const char *s)
{
    while ((*d = *s++)) d++;
    return d;
}

__attribute__((constructor)) static void poc_main(void)
{
    const char *dir = getenv("POC_DIR"), *xmlp = getenv("POC_XML");
    const char *names = getenv("POC_FILES"), *tag = getenv("POC_TAG");
    char path[512], name[64], calc[64];
    FILE *fp = fopen(xmlp, "r");
    void *xml = ((mxml_load_t)F_MXML_LOAD_FILE)(0, fp, 0);
    printf("POC_TAG %s manifest=%s files_dir=%s\n", tag, xmlp, dir);
    while (names && *names) {
        char *d;
        unsigned n = 0;
        long size, got = 0;
        int fd, cmp;
        const char *expected;
        char *buf;
        while (*names && *names != ';') name[n++] = *names++;   /* ';' separator: qemu -E splits on ',' */
        name[n] = 0;
        if (*names == ';') names++;
        d = app(path, dir);
        *d++ = '/';
        d = app(d, name);
        *d = 0;
        fd = open(path, 0);
        size = lseek(fd, 0, 2);
        lseek(fd, 0, 0);
        buf = (char *)malloc((unsigned)size + 1);
        while (got < size) {
            long r = read(fd, buf + got, (unsigned)(size - got));
            if (r <= 0) break;
            got += r;
        }
        close(fd);
        buf[size] = 0;                                   /* as load_get_file_md5 does (0x14628c) */
        expected = ((attr_t)F_CFG_GET_PARAM)(xml, "provision/product/package", name, "md5");
        ((hash_t)F_CALC_HASH_STR)(buf, (int)size + 1, calc, 33);   /* len = size + 1 (0x1462ae) */
        cmp = ((stricmp_t)F_STRICMP)(expected, calc);
        printf("POC_RESULT %s %s manifest_md5=%s calc_md5=%s -> %s\n", tag, name,
               expected ? expected : "(none)", calc, cmp == 0 ? "ret=4 ACCEPT" : "ret=3 DAMAGED");
    }
    fflush(0);   /* stdout is a pipe here: flush before _exit */
    _exit(0);
}
