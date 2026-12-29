/* Environment shim for qemu-user component emulation of the Enfortech AX3000 updater.
 * Only the environment around the vendor code is emulated; all verification logic
 * (header CRC, board check, flag gate, CRC32, RSA-3072/SHA-256, flash writer) is the
 * unmodified vendor code from libhi_upgrade.so / libhi_encrypt.so.
 *   - path redirect: /sys/firmware/devicetree/base, /proc/mtd, /dev/mtd*, /sys/class/mtd,
 *     /sys/devices/platform/sysenv  ->  $EMUV_OVL/...
 *   - hi_ipc_call(): "<svc>_call" is dispatched in-process to the exported "<svc>_ipc"
 *     handler (same routing the hi_appm daemon performs)
 *   - hi_get_board_info(): board name from the real DTB compatible property
 *   - MTD: /dev/mtdN backed by regular files, MEMGETINFO/MEMERASE/MEMGETBADBLOCK emulated
 *   - the vendor IPC background thread (needs the hi_ipc kernel module) is not started */
#define _GNU_SOURCE
typedef unsigned int u32;
typedef unsigned long size_t;
typedef long ssize_t;
typedef long long off_t;   /* musl: 64-bit off_t on 32-bit ARM */
extern void *dlsym(void *, const char *);
extern void *dlopen(const char *, int);
extern char *getenv(const char *);
extern int snprintf(char *, size_t, const char *, ...);
extern int strncmp(const char *, const char *, size_t);
extern int strcmp(const char *, const char *);
extern size_t strlen(const char *);
extern int fprintf(void *, const char *, ...);
extern void *stderr;
extern int ftruncate(int, off_t);
extern off_t lseek(int, off_t, int);
extern int close(int);
#define RTLD_NEXT ((void *)-1)
#define RTLD_DEFAULT ((void *)0)
static const char *PFX[] = { "/sys/firmware/devicetree/base", "/proc/mtd", "/dev/mtd", "/sys/class/mtd",
                             "/sys/devices/platform/sysenv", 0 };
static int (*r_open)(const char *, int, ...);
static void *(*r_fopen)(const char *, const char *);
static int (*r_access)(const char *, int);
static int (*r_ioctl)(int, unsigned long, ...);
static ssize_t (*r_write)(int, const void *, size_t);
static ssize_t (*r_pwrite)(int, const void *, size_t, off_t);
static int (*r_pthread_create)(void *, const void *, void *(*)(void *), void *);
static int (*r_close)(int);
static int g_threads_enabled;
static void init(void)
{
    if (r_open) return;
    r_open = (int (*)(const char *, int, ...))dlsym(RTLD_NEXT, "open");
    r_fopen = (void *(*)(const char *, const char *))dlsym(RTLD_NEXT, "fopen");
    r_access = (int (*)(const char *, int))dlsym(RTLD_NEXT, "access");
    r_ioctl = (int (*)(int, unsigned long, ...))dlsym(RTLD_NEXT, "ioctl");
    r_write = (ssize_t (*)(int, const void *, size_t))dlsym(RTLD_NEXT, "write");
    r_pwrite = (ssize_t (*)(int, const void *, size_t, off_t))dlsym(RTLD_NEXT, "pwrite");
    r_pthread_create = (int (*)(void *, const void *, void *(*)(void *), void *))dlsym(RTLD_NEXT, "pthread_create");
    r_close = (int (*)(int))dlsym(RTLD_NEXT, "close");
}
extern int unsetenv(const char *);
void emu_enable_threads(void)
{
    g_threads_enabled = 1;
    unsetenv("LD_PRELOAD");   /* keep the 32-bit shim out of host helpers started via system() */
}
int pthread_create(void *thread, const void *attr, void *(*fn)(void *), void *arg)
{
    init();
    if (!g_threads_enabled) {
        fprintf(stderr, "[shim] suppressed background thread (vendor IPC daemon thread)\n");
        if (thread) *(unsigned long *)thread = 0;
        return 0;
    }
    return r_pthread_create(thread, attr, fn, arg);
}
/* ---- synthetic flash (partition table from the firmware DTB) ---- */
static const struct { const char *name; u32 size; } PARTS[] = {
    { "mtd0", 0x00040000 }, { "mtd1", 0x00100000 }, { "mtd2", 0x00100000 }, { "mtd3", 0x00040000 },
    { "mtd4", 0x00040000 }, { "mtd5", 0x00200000 }, { "mtd6", 0x00200000 }, { "mtd7", 0x00200000 },
    { "mtd8", 0x00440000 }, { "mtd9", 0x00040000 }, { "mtd10", 0x00600000 }, { "mtd11", 0x00600000 },
    { "mtd12", 0x02d00000 }, { "mtd13", 0x02d00000 }, { "mtd14", 0x00cc0000 } };
static const char *PNAMES[] = { "esbc", "uboota", "ubootb", "enva", "envb", "fac", "cfga", "cfgb", "log",
                                "pstore", "kernela", "kernelb", "rootfsa", "rootfsb", "other" };
#define MAXFD 256
static int mtd_fd[MAXFD];
static int mtd_idx[MAXFD];
static int mtd_nfd;
#define ERASESIZE 0x10000
static void mtd_mark(int fd, int idx) { if (mtd_nfd < MAXFD) { mtd_fd[mtd_nfd] = fd; mtd_idx[mtd_nfd] = idx; mtd_nfd++; } }
static int mtd_find(int fd) { int i; for (i = 0; i < mtd_nfd; i++) if (mtd_fd[i] == fd) return mtd_idx[i]; return -1; }
static volatile int g_mtd_writes[15];
int emu_mtd_write_count(int idx) { return (idx >= 0 && idx < 15) ? g_mtd_writes[idx] : -1; }
static const char *redir(const char *path, char *buf, size_t n)
{
    const char *ovl = getenv("EMUV_OVL");
    int i;
    if (!path || !ovl) return path;
    for (i = 0; PFX[i]; i++) {
        size_t l = strlen(PFX[i]);
        if (strncmp(path, PFX[i], l) == 0) { snprintf(buf, n, "%s%s", ovl, path); return buf; }
    }
    return path;
}
int close(int fd)
{
    int i;
    init();
    for (i = 0; i < mtd_nfd; i++)
        if (mtd_fd[i] == fd) { mtd_fd[i] = mtd_fd[mtd_nfd - 1]; mtd_idx[i] = mtd_idx[mtd_nfd - 1]; mtd_nfd--; break; }
    if (!r_close) r_close = (int (*)(int))dlsym(RTLD_NEXT, "close");
    return r_close(fd);
}
int open(const char *path, int flags, ...)
{
    char buf[512]; unsigned mode = 0; int fd, idx = -1;
    const char *p;
    init();
    if (flags & 0100) { __builtin_va_list ap; __builtin_va_start(ap, flags); mode = __builtin_va_arg(ap, unsigned); __builtin_va_end(ap); }
    p = redir(path, buf, sizeof buf);
    fd = r_open(p, flags, mode);
    if (fd >= 0 && path && strncmp(path, "/dev/mtd", 8) == 0 && path[8] >= '0' && path[8] <= '9') {
        idx = path[8] - '0';
        if (path[9] >= '0' && path[9] <= '9') idx = idx * 10 + (path[9] - '0');
        if (idx >= 0 && idx < 15) {
            mtd_mark(fd, idx);
            fprintf(stderr, "[shim] open %s -> fd %d (synthetic flash partition %s, %u bytes)\n", path, fd, PNAMES[idx], PARTS[idx].size);
        }
    }
    return fd;
}
void *fopen(const char *path, const char *mode)
{
    char buf[512];
    init();
    return r_fopen(redir(path, buf, sizeof buf), mode);
}
int access(const char *path, int mode)
{
    char buf[512];
    init();
    return r_access(redir(path, buf, sizeof buf), mode);
}
#define MEMGETINFO        0x80204d01UL
#define MEMERASE          0x40084d02UL
#define MEMGETREGIONCOUNT 0x40044d06UL
#define MEMGETBADBLOCK    0x40084d0bUL
#define MEMSETBADBLOCK    0x40084d0cUL
#define MEMGETSIZE        0x80044d13UL
struct mtd_info_user { unsigned char type; u32 flags; u32 size; u32 erasesize; u32 writesize; u32 oobsize; unsigned long long padding; };
struct erase_info_user { u32 start; u32 length; };
int ioctl(int fd, unsigned long request, ...)
{
    __builtin_va_list ap; void *arg; int idx;
    init();
    __builtin_va_start(ap, request); arg = __builtin_va_arg(ap, void *); __builtin_va_end(ap);
    idx = mtd_find(fd);
    if (idx < 0) return r_ioctl(fd, request, arg);
    switch (request) {
    case MEMGETINFO: {
        struct mtd_info_user *mi = arg;
        __builtin_memset(mi, 0, sizeof *mi);
        mi->type = 3; mi->flags = 0x400; mi->size = PARTS[idx].size; mi->erasesize = ERASESIZE; mi->writesize = 1;
        ftruncate(fd, PARTS[idx].size);
        return 0; }
    case MEMERASE: {
        struct erase_info_user *ei = arg;
        static char ff[65536];
        u32 off, end = ei->start + ei->length;
        if (end > PARTS[idx].size) end = PARTS[idx].size;
        if (ftruncate(fd, (off_t)PARTS[idx].size) != 0) return -1;
        __builtin_memset(ff, 0xff, sizeof ff);
        for (off = ei->start; off < end; ) {
            u32 n = end - off > sizeof ff ? sizeof ff : end - off;
            lseek(fd, off, 0);
            if (r_write(fd, ff, n) != (ssize_t)n) return -1;
            off += n;
        }
        fprintf(stderr, "[shim] MTD erase %s start=0x%x length=0x%x\n", PNAMES[idx], ei->start, ei->length);
        return 0; }
    case MEMGETBADBLOCK: return 0;
    case MEMSETBADBLOCK: return 0;
    case MEMGETREGIONCOUNT: *(int *)arg = 0; return 0;
    case MEMGETSIZE: *(u32 *)arg = PARTS[idx].size; return 0;
    default:
        fprintf(stderr, "[shim] unhandled MTD ioctl 0x%lx on %s\n", request, PNAMES[idx]);
        return -1;
    }
}
static void log_mtd_write(int idx, const char *fn, off_t off, const void *buf, size_t n)
{
    const unsigned char *b = buf; char txt[33]; size_t i, m = n < 32 ? n : 32;
    for (i = 0; i < m; i++) txt[i] = (b[i] >= 32 && b[i] < 127) ? b[i] : '.';
    txt[m] = 0;
    fprintf(stderr, "[shim] MTD %s %s offset=0x%lx length=%lu first=\"%s\"\n", fn, PNAMES[idx], (unsigned long)off, (unsigned long)n, txt);
}
ssize_t write(int fd, const void *buf, size_t n)
{
    int idx;
    init();
    idx = mtd_find(fd);
    if (idx >= 0) { g_mtd_writes[idx]++; log_mtd_write(idx, "write", lseek(fd, 0, 1), buf, n); }
    return r_write(fd, buf, n);
}
ssize_t pwrite(int fd, const void *buf, size_t n, off_t off)
{
    int idx;
    init();
    idx = mtd_find(fd);
    if (idx >= 0) { g_mtd_writes[idx]++; log_mtd_write(idx, "pwrite", off, buf, n); }
    return r_pwrite(fd, buf, n, off);
}
/* ---- IPC: in-process dispatch, as performed by the hi_appm daemon ---- */
int hi_ipc_call(const char *name, void *buf, int len)
{
    char sym[128];
    size_t n;
    init();
    if (!name) return -1;
    n = strlen(name);
    if (n >= 13 && strncmp(name, "hi_hi_sysinfo", 13) == 0) {
        /* sysinfo service (libhi_sysinfo.so) needs the hi_appm daemon; answered with an empty record */
        __builtin_memset(buf, 0, (size_t)len);
        fprintf(stderr, "[shim] ipc %s -> empty sysinfo record (%d bytes)\n", name, len);
        return 0;
    }
    if (n > 5 && strcmp(name + n - 5, "_call") == 0 && n < sizeof sym - 5) {
        void *f;
        snprintf(sym, sizeof sym, "%.*s_ipc", (int)(n - 5), name);
        f = dlsym(RTLD_DEFAULT, sym);
        if (!f) {   /* service lives in a module that hi_appm loads separately */
            static const char *MODS[] = { "libhi_sysinfo.so", "libhi_board.so", "libhi_ucm.so", 0 };
            int m;
            for (m = 0; MODS[m] && !f; m++) {
                void *mh = dlopen(MODS[m], 0x102);
                if (mh) f = dlsym(mh, sym);
            }
        }
        if (f) {
            int (*fn)(void *, int) = (int (*)(void *, int))f;
            int rc = fn(buf, len);
            fprintf(stderr, "[shim] ipc %s -> %s() rc=0x%x\n", name, sym, (unsigned)rc);
            return rc;
        }
    }
    fprintf(stderr, "[shim] ipc %s: not emulated\n", name);
    return -1;
}
/* ---- board info: board name from the real DTB root compatible property ---- */
extern ssize_t read(int, void *, size_t);
static char g_board[20];
void hi_get_board_info(void *out)
{
    char buf[64];
    const char *p = g_board;
    int fd, n, i;
    init();
    __builtin_memset(out, 0, 48);
    if (!g_board[0]) {
        fd = open("/sys/firmware/devicetree/base/compatible", 0);
        n = fd >= 0 ? (int)read(fd, buf, sizeof buf - 1) : 0;
        if (fd >= 0) close(fd);
        buf[n > 0 ? n : 0] = 0;
        if (n > 5 && (strncmp(buf, "hsan-", 5) == 0 || strncmp(buf, "hsan,", 5) == 0)) p = buf + 5;
        for (i = 0; i < 19 && p[i] && p[i] != 32; i++) g_board[i] = p[i];
        g_board[i] = 0;
        fprintf(stderr, "[shim] hi_get_board_info() -> board=\"%s\" (from DTB compatible)\n", g_board);
    }
    for (i = 0; i < 19 && g_board[i]; i++) ((char *)out)[20 + i] = g_board[i];
}

/* ---- factory env area ("enva"/"envb" MTD partitions are not part of the update image) ----
 * The updater reads the U-Boot-style env variable "bootflag" ("a"/"b" = active A/B slot)
 * through hi_sys_env_get(). The synthetic environment reports slot "a" (the state of a
 * factory-fresh device); hi_sys_env_set() is logged and acknowledged. */
extern char *strncpy(char *, const char *, size_t);
int hi_sys_env_get(const char *key, void *value, unsigned size)
{
    const char *v = "0";
    init();
    if (key && strcmp(key, "bootflag") == 0) { v = getenv("EMUV_BOOTFLAG"); if (!v) v = "a"; }
    if (size == 0) return -1;
    strncpy((char *)value, v, size - 1);
    ((char *)value)[size - 1] = 0;
    fprintf(stderr, "[shim] hi_sys_env_get(\"%s\") -> \"%s\"\n", key ? key : "(null)", v);
    return 0;
}
int hi_sys_env_set(const char *key, const void *value, unsigned size)
{
    init();
    fprintf(stderr, "[shim] hi_sys_env_set(\"%s\", \"%s\") acknowledged\n", key ? key : "(null)", (const char *)value);
    return 0;
}

/* ---- neighbouring vendor services (event notifier, config manager) ----
 * The updater module registers with them at init; in component emulation they are
 * stubbed (the real ones live in the hi_appm daemon and talk over IPC). */
static char g_notifier_handle[64];
void *hi_notifier_create(const char *name, void *b, void *c, void *d)
{
    fprintf(stderr, "[shim] hi_notifier_create(\"%s\") stubbed\n", name ? name : "(null)");
    return g_notifier_handle;
}
int hi_notifier_reg(void *a, void *b, void *c, void *d) { fprintf(stderr, "[shim] hi_notifier_reg() stubbed\n"); return 0; }
int hi_notifier_unreg(void *a, void *b, void *c, void *d) { return 0; }
int hi_notifier_call(void *a, void *b, void *c, void *d) { fprintf(stderr, "[shim] hi_notifier_call() stubbed\n"); return 0; }
int hi_notifier_destroy(void *a, void *b, void *c, void *d) { return 0; }
int cfmSetObj(const char *name, void *obj, int len, void *d)
{
    fprintf(stderr, "[shim] cfmSetObj(\"%s\", len=%d) stubbed\n", name ? name : "(null)", len);
    return 0;
}
