/* devmgr_shim.c - lab stand-in for two device services that the substitute kernel cannot run
 * (B15-24 emulation of Flyingvoice P23G V0.13.9.2 on qemu-system-mipsel / Linux 4.19 Malta).
 *
 * 1. The vendor status store lives in kernel module devmanage_test.ko (Linux 5.4.179) behind
 *    /dev/fv_devmanage. It cannot load on the substitute kernel, so every
 *    dev_manager_status_get() of the vendor library fails ("fv_devmanage_init: No such device or
 *    address"). This preload implements ONLY the two library accessors
 *        int dev_manager_status_get(const char *key, char *dst)
 *        int dev_manager_status_set(const char *key, const char *value)
 *    on top of a plain file, plus the device identity values. No verification logic.
 * 2. No syslog daemon is running in the VM (its enable flag lives in NVRAM), so the updater's
 *    syslog("[EX]...") diagnostics would be lost. syslog() is re-routed to stderr unchanged.
 *
 * No vendor binary or script is modified; the update logic under test (libmtd_op.so) is untouched.
 *
 * Build: clang --target=mipsel-linux-musl -march=mips32r2 -mabi=32 -msoft-float -ffreestanding
 *        -fPIC -shared -nostdlib -fuse-ld=lld -O2 -Wl,--hash-style=sysv -o devmgr_shim.so devmgr_shim.c
 */
extern unsigned int strlen(const char *);
extern int strcmp(const char *, const char *);
extern int strncmp(const char *, const char *, unsigned int);
extern int dprintf(int, const char *, ...);
extern int vsnprintf(char *, unsigned int, const char *, __builtin_va_list);
extern int open(const char *, int, ...);
extern long read(int, void *, unsigned int);
extern long write(int, const void *, unsigned int);
extern int close(int);

#define STORE      "/tmp/.lab_devmgr_store"
#define O_RDWR      2
#define O_CREAT     0x0100
#define O_TRUNC     0x0200

static char *copy(char *dst, const char *v, unsigned int cap)
{
    unsigned int i = 0;
    if (!dst) return 0;
    if (v) for (; v[i] && i < cap - 1; ++i) dst[i] = v[i];
    dst[i] = 0;
    return dst;
}

static char page[16384];

static int load(void)
{
    int fd = open(STORE, 0, 0);   /* O_RDONLY */
    long n;
    if (fd < 0) return 0;
    n = read(fd, page, sizeof page - 1);
    close(fd);
    if (n < 0) n = 0;
    page[n] = 0;
    return (int)n;
}

/* value of "key=..." line in page, NUL terminated in tmp */
static const char *lookup(const char *key)
{
    unsigned int kl = strlen(key);
    const char *p = page;
    static char tmp[160];
    while (*p) {
        const char *e = p;
        while (*e && *e != '\n') ++e;
        if ((unsigned int)(e - p) > kl && !strncmp(p, key, kl) && p[kl] == '=') {
            unsigned int i;
            for (i = 0; p[kl + 1 + i] && p[kl + 1 + i] != '\n' && i < sizeof tmp - 1; ++i) tmp[i] = p[kl + 1 + i];
            tmp[i] = 0;
            return tmp;
        }
        p = *e ? e + 1 : e;
    }
    return 0;
}

/* Device identity. dev.conf:7-9 gives sw_version/buildtime/product_id. The hardware name and
 * revision are read from the board by the vendor driver on a real phone; here the emulated device
 * is declared as the product under test (P23G, hardware revision "1": the gate at 0x9f00-0x9fa0
 * takes the first token of hw_version and "1" is accepted for the P23G line of SUPPORT_HW_LIST). */
static const char *identity(const char *k)
{
    if (!strcmp(k, "sw_version")) return "V0.13.9.2";        /* dev.conf:7  */
    if (!strcmp(k, "buildtime"))  return "202604281549";     /* dev.conf:9  */
    if (!strcmp(k, "product_id")) return "p2x_flyingvoice";  /* dev.conf:8  */
    if (!strcmp(k, "hw_device"))  return "P23G";
    if (!strcmp(k, "hw_version")) return "1";
    /* dev.conf has no loader_ver line; on hardware the value comes from the loader environment.
     * Assumed "0.1": the only loader line accepted by the vendor image is SUPPORT_LD_LIST=allow 0.0.x 0.1.x. */
    if (!strcmp(k, "loader_ver")) return "0.1";
    return 0;   /* every other key (has_image_signing, no_allow_downgrade, ...) is absent on the device */
}

int dev_manager_status_get(const char *key, char *dst)
{
    const char *v;
    if (!key) key = "";
    load();
    v = lookup(key);
    if (!v) v = identity(key);
    if (!v) v = "";
    copy(dst, v, 32);
    dprintf(2, "[shim] status_get(\"%s\") -> \"%s\"\n", key, v);
    return 0;
}

int dev_manager_status_set(const char *key, const char *value)
{
    unsigned int kl, n = 0, i = 0;
    char out[16384];
    const char *p;
    int fd;
    if (!key) key = "";
    if (!value) value = "";
    kl = strlen(key);
    load();
    /* copy every line except the one being replaced */
    p = page;
    while (*p) {
        const char *e = p;
        while (*e && *e != '\n') ++e;
        if (!((unsigned int)(e - p) > kl && !strncmp(p, key, kl) && p[kl] == '=')) {
            while (p < e && n < sizeof out - 1) out[n++] = *p++;
            if (*p == '\n' && n < sizeof out - 1) out[n++] = *p++;
        }
        p = *e ? e + 1 : e;
    }
    for (i = 0; key[i] && n < sizeof out - 1; ++i) out[n++] = key[i];
    if (n < sizeof out - 1) out[n++] = '=';
    for (i = 0; value[i] && n < sizeof out - 1; ++i) out[n++] = value[i];
    if (n < sizeof out - 1) out[n++] = '\n';
    fd = open(STORE, O_RDWR | O_CREAT | O_TRUNC, 0x180);
    if (fd >= 0) { if (write(fd, out, n) < 0) {} close(fd); }
    dprintf(2, "[shim] status_set(\"%s\", \"%s\")\n", key, value);
    return 0;
}

int dev_manager_cfg_set(const char *key, const char *value)
{
    dprintf(2, "[shim] cfg_set(\"%s\", \"%s\") ignored\n", key ? key : "", value ? value : "");
    return 0;
}

/* re-route the updater's syslog() diagnostics to stderr (no syslog daemon in the VM) */
void syslog(int prio, const char *fmt, ...)
{
    char buf[512];
    int n;
    __builtin_va_list ap;
    __builtin_va_start(ap, fmt);
    n = vsnprintf(buf, sizeof buf, fmt, ap);
    __builtin_va_end(ap);
    dprintf(2, "[syslog->stderr] %s%s", buf, (n > 0 && buf[n - 1] != '\n') ? "\n" : "");
}
