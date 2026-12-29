/* emu_fwcore.c -- minimal freestanding i386 harness (no libc, raw int 0x80 syscalls).
 *
 * Loads the REAL DFL-870 fwcore.cfx PE image ("Clavister Firewall Core", PE32 i386,
 * ImageBase 0x10000000) at its preferred base, installs a fake cOS Core memory-handle
 * object (callback mode) that serves the bytes of an FPKG package file, and calls the
 * vendor's own FPKG verifier function (VA 0x1075CBA0, cdecl: int verify(int handle, int *err)).
 *
 * Build: clang --target=i386-linux-gnu -O1 -fno-builtin -nostdlib -static -fuse-ld=lld -o emu_fwcore emu_fwcore.c
 * Run:   qemu-i386 ./emu_fwcore <fwcore.pe> <package.fpkg> <vendor_class> <model> <product>
 */
typedef unsigned char u8;
typedef unsigned short u16;
typedef unsigned int u32;

#define NULL ((void *)0)
#define PROT_RW 3
#define PROT_RWX 7
#define MAP_PRIV_ANON 0x22
#define MAP_FIXED 0x10

static int sys(int n, int a, int b, int c)
{
    int r;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(n), "b"(a), "c"(b), "d"(c) : "memory");
    return r;
}
static int sys_mmap2(void *addr, u32 len, int prot, int flags, int fd, u32 pgoff)
{
    int r;
    register int a __asm__("ebx") = (int)addr;
    register int l __asm__("ecx") = (int)len;
    register int p __asm__("edx") = prot;
    register int f __asm__("esi") = flags;
    register int d __asm__("edi") = fd;
    register int o __asm__("ebp") = (int)pgoff;
    __asm__ volatile("int $0x80" : "=a"(r) : "a"(192), "b"(a), "c"(l), "d"(p), "S"(f), "D"(d), "r"(o) : "memory");
    return r;
}

__attribute__((used)) void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *dd = d; const u8 *ss = s;
    while (n--) *dd++ = *ss++;
    return d;
}
__attribute__((used)) void *memset(void *d, int c, unsigned n)
{
    u8 *dd = d;
    while (n--) *dd++ = (u8)c;
    return d;
}
__attribute__((used)) unsigned strlen(const char *s)
{
    unsigned n = 0;
    while (s[n]) n++;
    return n;
}
static int streq(const char *a, const char *b)
{
    while (*a && *a == *b) { a++; b++; }
    return *a == *b;
}
static void out(const char *s) { sys(4, 1, (int)s, (int)strlen(s)); }
static void out_hex(u32 v)
{
    char b[11]; int i;
    b[0] = '0'; b[1] = 'x';
    for (i = 0; i < 8; i++) { int nib = (v >> (28 - 4 * i)) & 0xf; b[2 + i] = nib < 10 ? '0' + nib : 'a' + nib - 10; }
    b[10] = '\n';
    sys(4, 1, (int)b, 11);
}
static void out_dec(int v)
{
    char b[16]; int i = 15, neg = 0;
    unsigned u = (unsigned)v;
    if (v < 0) { neg = 1; u = (unsigned)(-(v + 1)) + 1u; }
    if (!u) b[i--] = '0';
    while (u) { b[i--] = '0' + (u % 10); u /= 10; }
    if (neg) b[i--] = '-';
    sys(4, 1, (int)&b[i + 1], 15 - i);
}
static void out_decnl(int v) { out_dec(v); out("\n"); }

/* ---------------- heap (bump allocator) ---------------- */
static u32 heap_base, heap_ptr, heap_end;
static void heap_init(u32 base, u32 size)
{
    int r = sys_mmap2((void *)base, size, PROT_RW, MAP_PRIV_ANON | MAP_FIXED, -1, 0);
    if (r != (int)base) { out("FATAL: heap mmap failed\n"); sys(1, 9, 0, 0); }
    heap_base = heap_ptr = base; heap_end = base + size;
}
static void *heap_alloc(u32 n)
{
    u32 p = (heap_ptr + 15) & ~15u;
    if (p + n > heap_end) { out("FATAL: heap exhausted: used "); out_dec((int)(p - heap_base)); out(" + request "); out_decnl((int)n); sys(1, 9, 0, 0); }
    heap_ptr = p + n;
    return (void *)p;
}

static u8 *read_file(const char *path, u32 *size)
{
    int fd = sys(5, (int)path, 0, 0);
    int sz, got = 0;
    u8 *buf;
    if (fd < 0) { out("FATAL: cannot open "); out(path); out("\n"); sys(1, 9, 0, 0); }
    sz = sys(19, fd, 0, 2);           /* lseek(fd, 0, SEEK_END) */
    sys(19, fd, 0, 0);                /* lseek(fd, 0, SEEK_SET) */
    buf = heap_alloc((u32)sz + 1);
    while (got < sz) {
        int r = sys(3, fd, (int)(buf + got), sz - got);
        if (r <= 0) break;
        got += r;
    }
    sys(6, fd, 0, 0);
    *size = (u32)got;
    return buf;
}

/* ---------------- imported-function stubs (FWLoader.cfx IAT) ---------------- */
#define S(n) __asm__(".text\n.balign 16\n.globl iat_stub" #n "\niat_stub" #n ":\n push $" #n "\n jmp iat_trap\n");
S(0) S(1) S(2) S(3) S(4) S(5) S(6) S(7) S(8) S(9) S(10) S(11) S(12) S(13) S(14) S(15)
S(16) S(17) S(18) S(19) S(20) S(21) S(22) S(23) S(24) S(25) S(26) S(27) S(28) S(29) S(30) S(31)
S(32) S(33) S(34) S(35) S(36) S(37) S(38) S(39) S(40) S(41) S(42) S(43) S(44) S(45) S(46) S(47)

__attribute__((naked)) void iat_trap(void)
{
    __asm__ volatile(
        "pusha\n"
        "call iat_trap_c\n"
        "mov %eax, 28(%esp)\n"     /* overwrite saved EAX with the handler result */
        "popa\n"
        "add $4, %esp\n"           /* drop stub index */
        "ret\n");
}
#define MAX_IMPORTS 48
extern const char iat_stub0;
static const char *import_names[MAX_IMPORTS];
static int import_count;
static int iat_log_enabled = 1;

int __attribute__((noinline)) iat_trap_c(void)
{
    u32 *sp;
    int idx, ret = 0;
    u32 *args;
    __asm__ volatile("mov %%esp, %0" : "=r"(sp));
    idx = (int)sp[9];
    args = &sp[11];
    if (idx < 0 || idx >= import_count) return 0;
    if (streq(import_names[idx], "MallocHigh")) {
        ret = (int)heap_alloc(args[0] ? args[0] : 16);
    } else if (streq(import_names[idx], "FreeHigh")) {
        ret = 0;
    } else if (streq(import_names[idx], "ReallocHigh")) {
        void *p = heap_alloc(args[1] ? args[1] : 16);
        if (args[0]) memcpy(p, (void *)args[0], args[1]);
        ret = (int)p;
    } else {
        if (iat_log_enabled) { out("  [fwloader import called] "); out(import_names[idx]); out("() -> 0\n"); }
        ret = 0;
    }
    return ret;
}

/* ---------------- fake cOS memory handle (callback mode) ---------------- */
typedef struct { const u8 *buf; u32 len; u32 pos, total; } pkg_t;
static pkg_t g_pkg;

int read_cb(void *dest, int len, pkg_t *c)
{
    u32 n = c->len - c->pos;
    if ((int)n > len) n = (u32)len;
    if (n) memcpy(dest, c->buf + c->pos, n);
    c->pos += n;
    c->total += n;
    return (int)n;
}
int close_cb(pkg_t *c) { c->pos = 0; return 1; }   /* release rewinds the handle, like fwcore 0x10759660 does for chunk/memory handles */
int size_cb(pkg_t *c) { return (int)c->len; }

/* ---------------- PE32 loader ---------------- */
static u32 image_base, image_size;
static u32 rva2ptr(u32 rva) { return image_base + rva; }

static void load_pe(const char *path)
{
    u32 fsz, pe, nsec, opt, ohsz, i, szhdr;
    u8 *f = read_file(path, &fsz);
    pe = *(u32 *)(f + 0x3c);
    if (f[0] != 'M' || f[1] != 'Z' || *(u32 *)(f + pe) != 0x00004550) { out("FATAL: not a PE32 file\n"); sys(1, 9, 0, 0); }
    nsec = *(u16 *)(f + pe + 6);
    ohsz = *(u16 *)(f + pe + 20);
    opt = pe + 24;
    image_base = *(u32 *)(f + opt + 28);
    image_size = *(u32 *)(f + opt + 56);
    szhdr = *(u32 *)(f + opt + 60);
    if (sys_mmap2((void *)image_base, image_size, PROT_RWX, MAP_PRIV_ANON | MAP_FIXED, -1, 0) != (int)image_base) {
        out("FATAL: image mmap failed\n"); sys(1, 9, 0, 0);
    }
    memcpy((void *)image_base, f, szhdr);
    for (i = 0; i < nsec; i++) {
        u8 *sh = f + opt + ohsz + 40 * i;
        u32 va = *(u32 *)(sh + 12), rsz = *(u32 *)(sh + 16), ro = *(u32 *)(sh + 20);
        if (rsz && ro + rsz <= fsz) memcpy((void *)(image_base + va), f + ro, rsz);
    }
    /* import directory: fill the IAT with trap stubs */
    {
        u32 imp_rva = *(u32 *)(f + opt + 96 + 8), imp_off = 0, k;
        for (k = 0; k < nsec; k++) {
            u8 *sh = f + opt + ohsz + 40 * k;
            u32 va = *(u32 *)(sh + 12), rsz = *(u32 *)(sh + 16), ro = *(u32 *)(sh + 20);
            if (imp_rva >= va && imp_rva < va + rsz) imp_off = ro + (imp_rva - va);
        }
        if (imp_off) {
            u8 *desc = f + imp_off;
            while (*(u32 *)(desc + 12)) {
                u32 oft = *(u32 *)(desc), ft = *(u32 *)(desc + 16), t = 0, j;
                for (k = 0; k < nsec; k++) {
                    u8 *sh = f + opt + ohsz + 40 * k;
                    u32 va = *(u32 *)(sh + 12), rsz = *(u32 *)(sh + 16), ro = *(u32 *)(sh + 20);
                    if (oft >= va && oft < va + rsz) t = ro + (oft - va);
                }
                for (j = 0; ; j++) {
                    u32 v = *(u32 *)(f + t + 4 * j);
                    if (!v || import_count >= MAX_IMPORTS) break;
                    import_names[import_count] = (const char *)rva2ptr((v & 0x7fffffff) + 2);
                    *(u32 *)rva2ptr(ft + 4 * j) = (u32)(iat_stub0 + 16 * import_count);
                    import_count++;
                }
                desc += 20;
            }
        }
    }
}

__attribute__((naked)) static void switch_stack_impl(u32 new_sp, void (*fn)(void))
{
    __asm__ volatile("mov 4(%esp), %eax\n mov 8(%esp), %edx\n mov %eax, %esp\n call *%edx\n");
}

typedef int (*verify_fn)(int handle, int *err);
typedef int (*install_fn)(int handle, int *out, int *err);

/* ---------------- SIGSEGV diagnostics ---------------- */
struct k_sigaction { void (*handler)(int, void *, void *); unsigned long flags; void (*restorer)(void); unsigned long mask[2]; };
__attribute__((naked)) static void sig_restorer(void) { __asm__ volatile("mov $119, %eax\n int $0x80\n"); }
static void segv_handler(int sig, void *si, void *uc)
{
    u32 *u = (u32 *)uc;
    u32 eip = u[76 / 4], eax = u[64 / 4], esp = u[88 / 4], err = u[72 / 4];
    u32 *st = (u32 *)esp;
    int i, shown = 0;
    (void)sig;
    out("\n[emu] SIGSEGV: eip="); out_hex(eip);
    out("[emu] fault addr="); out_hex(((u32 *)si)[3]);
    out("[emu] eax="); out_hex(eax);
    out("[emu] esp="); out_hex(esp);
    out("[emu] err="); out_hex(err);
    out("[emu] stack words inside fwcore image (possible return addresses):\n");
    for (i = 0; i < 8192 && (u32)&st[i] < 0x71000000 && shown < 48; i++)
        if (st[i] >= image_base && st[i] < image_base + image_size) { out("  "); out_hex(st[i]); shown++; }
    sys(1, 139, 0, 0);
}


/* ---------------- fake flash VFS: hooks that replace the cOS Core file API ---------------- */
#define MAXFILES 12
typedef struct { char name[16]; u8 *data; u32 size, cap, pos; int writing, written; } vfile_t;
static vfile_t vfs[MAXFILES];
static int vfs_n;

static void name_copy(char *dst, const char *src)
{
    int i;
    for (i = 0; i < 15 && src[i]; i++) dst[i] = src[i];
    dst[i] = 0;
}
static vfile_t *vfs_find(const char *name)
{
    int i;
    for (i = 0; i < vfs_n; i++) if (streq(vfs[i].name, name)) return &vfs[i];
    return NULL;
}
static vfile_t *vfs_new(const char *name)
{
    vfile_t *f = &vfs[vfs_n++];
    name_copy(f->name, name);
    f->data = NULL; f->size = f->cap = f->pos = 0; f->writing = f->written = 0;
    return f;
}
static void vfs_seed(const char *name, u32 size)          /* file already present on the device flash */
{
    vfile_t *f = vfs_new(name);
    f->data = heap_alloc(size);
    memset(f->data, 0, size);
    f->size = f->cap = size;
}
static void vfs_ensure(vfile_t *f, u32 need)
{
    if (need > f->cap) {
        u32 ncap = f->cap * 2;
        u8 *p;
        if (ncap < need + 0x1000) ncap = need + 0x1000;      /* grow geometrically */
        p = heap_alloc(ncap);
        if (f->size) memcpy(p, f->data, f->size);
        f->data = p; f->cap = ncap;
    }
}

int h_fopen(const char *name, const char *mode)
{
    vfile_t *f;
    out("  [vfs] fopen(\""); out(name); out("\", \""); out(mode); out("\")");
    if (mode[0] == 'r') {
        f = vfs_find(name);
        if (!f) { out(" = NULL\n"); return 0; }
        f->pos = 0; f->writing = 0;
    } else {
        f = vfs_find(name);
        if (!f) f = vfs_new(name);
        f->size = 0; f->pos = 0; f->writing = 1;
    }
    out(" = "); out_hex((u32)f);
    return (int)f;
}
int h_fseek(int fp, int off, int whence)
{
    vfile_t *f = (vfile_t *)fp;
    if (whence == 2) f->pos = f->size; else if (whence == 0) f->pos = (u32)off; else f->pos += (u32)off;
    return 0;
}
int h_ftell(int fp)
{
    vfile_t *f = (vfile_t *)fp;
    return (int)f->pos;
}
int h_fclose(int fp)
{
    vfile_t *f = (vfile_t *)fp;
    out("  [vfs] fclose(\""); out(f->name); out("\") = 0, file size now "); out_decnl((int)f->size);
    return 0;
}
int h_remove(const char *name)
{
    vfile_t *f = vfs_find(name);
    out("  [vfs] remove(\""); out(name); out("\")\n");
    if (f) f->size = 0;
    return 0;
}
int h_fwrite(const void *buf, int len, int fp)          /* cOS Core order: fwrite(data, size, file) */
{
    vfile_t *f = (vfile_t *)fp;
    int first = (f->size == 0);
    vfs_ensure(f, f->size + (u32)len);
    memcpy(f->data + f->size, buf, (unsigned)len);
    f->size += (u32)len; f->pos = f->size;
    if (first) { out("  [vfs] fwrite(\""); out(f->name); out("\", first chunk "); out_dec(len); out(" bytes) = "); out_decnl(len); }
    return len;
}
int h_commit(const char *name, const char *tmp, int flag)   /* 0x10046C8D: install tmp as name */
{
    vfile_t *t = vfs_find(tmp), *f = vfs_find(name);
    (void)flag;
    if (!t) return 0;
    if (!f) f = vfs_new(name);
    f->data = t->data; f->cap = t->cap; f->size = t->size; f->written = 1;
    t->data = NULL; t->cap = 0; t->size = 0;
    out("  [vfs] commit: "); out(tmp); out(" installed as "); out(name); out(" ("); out_dec((int)f->size); out(" bytes)\n");
    return 1;
}
int h_handle_seek(int handle, int len, int whence)          /* 0x10759F30: seek inside the package handle */
{
    (void)handle; (void)whence;
    g_pkg.pos += (u32)len;
    return 1;
}
int h_freespace(int which) { out("  [vfs] free-space("); out_dec(which); out(") = 67108864\n"); return 0x4000000; }
int h_namecheck(const char *name, int flag) { (void)name; (void)flag; return 1; }
int h_noop(int a) { (void)a; out("  [vfs] handle-close-stub\n"); return 0; }
int h_log(void) { out("  [vfs] (error log call suppressed)\n"); return 0; }

static void hook(u32 rva, void *fn)                          /* overwrite function entry with jmp rel32 */
{
    u32 va = image_base + rva, rel = (u32)fn - (image_base + rva + 5);
    u8 *p = (u8 *)va;
    p[0] = 0xe9;
    p[1] = rel & 0xff; p[2] = (rel >> 8) & 0xff; p[3] = (rel >> 16) & 0xff; p[4] = (rel >> 24) & 0xff;
}
static void install_vfs_hooks(void)
{
    hook(0x7a8c50, h_fopen);      /* fopen(name, mode) */
    hook(0x7aaef0, h_fseek);      /* fseek */
    hook(0x7aaff0, h_ftell);      /* ftell */
    hook(0x7a8d90, h_fclose);     /* fclose */
    hook(0x7a8e60, h_remove);     /* remove */
    hook(0x7a8e10, h_fwrite);     /* fwrite */
    hook(0x046c8d, h_commit);     /* commit/rename helper */
    hook(0x759f30, h_handle_seek);
    hook(0x75a3f0, h_freespace);  /* flash free-space query */
    hook(0x0b1970, h_namecheck);
    hook(0x759d10, h_noop);
    hook(0x075160, h_log);
    vfs_seed("qmbundle.cfx", 3429991);    /* sizes of the files on a real DFL-870 flash */
    vfs_seed("qmbundle.pdb", 1025736);
    vfs_seed("timezone.db", 503802);
    vfs_seed("change.log", 865);
    vfs_seed("fwcore.cfx", 6146765);
    vfs_seed("webui.rc", 7198383);
    vfs_seed("fwloader.cfx", 204850);
    vfs_seed("cli.cfx", 16142);
    vfs_seed("editor.cfx", 47950);
    vfs_seed("bootmenu.cfx", 55026);
    vfs_seed("sslvpn.exe", 765688);
}
static void dump_flash(void)
{
    int i, j;
    for (i = 0; i < vfs_n; i++) {
        char path[40];
        int fd;
        u32 off = 0;
        if (!vfs[i].size || !vfs[i].data || !vfs[i].written) continue;
        out("  [flash] "); out(vfs[i].name); out(": "); out_dec((int)vfs[i].size); out(" bytes written, content starts: \"");
        for (j = 0; j < 110 && (u32)j < vfs[i].size; j++) {
            u8 c = vfs[i].data[j];
            char t[2];
            t[0] = (c >= 32 && c < 127) ? (char)c : '.';
            t[1] = 0;
            out(t);
        }
        out("\"\n");
        name_copy(path, "flash_");
        for (j = 0; vfs[i].name[j]; j++) path[6 + j] = vfs[i].name[j];
        path[6 + j] = 0;
        fd = sys(5, (int)path, 0x241, 0x1a4);          /* O_WRONLY|O_CREAT|O_TRUNC, 0644 */
        if (fd >= 0) {
            while (off < vfs[i].size) {
                int r = sys(4, fd, (int)(vfs[i].data + off), (int)(vfs[i].size - off));
                if (r <= 0) break;
                off += (u32)r;
            }
            sys(6, fd, 0, 0);
        }
    }
}

static const char *g_model, *g_product;
static int g_vendor_class, g_install;
static char *g_pe_path, *g_pkg_path;

static void run(void)
{
    u32 *obj, *cb, pkgsz;
    u8 *pkg;
    int err = 0, ret, r1, r2, r3;
    u8 tmp[16];
    verify_fn verify;
    install_fn installer;
    int (*lock_fn)(int, int);
    int (*read_fn)(void *, int, int);
    int (*unlock_fn)(int);
    struct k_sigaction sa;

    heap_init(0x50000000, 0x10000000);
    load_pe(g_pe_path);
    /* vendor function addresses (must be taken after load_pe() set image_base) */
    verify = (verify_fn)(image_base + 0x75cba0);            /* FPKG verifier */
    installer = (install_fn)(image_base + 0x75d820);         /* entry installer (writes the flash VFS) */
    lock_fn = (int (*)(int, int))(image_base + 0x7595f0);   /* handle lock */
    read_fn = (int (*)(void *, int, int))(image_base + 0x759710); /* handle read */
    unlock_fn = (int (*)(int))(image_base + 0x759660);      /* handle release */

    /* device identity globals that cOS Core fills at boot (BSS in this image) */
    *(u32 *)rva2ptr(0xec68c0) = (u32)g_vendor_class;      /* vendor class index: 0=Clavister 1=D-Link */
    memcpy((char *)rva2ptr(0x1600f7c), g_model, strlen(g_model) + 1);
    memcpy((char *)rva2ptr(0x1052588), g_product, strlen(g_product) + 1);

    pkg = read_file(g_pkg_path, &pkgsz);
    g_pkg.buf = pkg; g_pkg.len = pkgsz; g_pkg.pos = 0;

    obj = heap_alloc(0x200); memset(obj, 0, 0x200);
    cb = heap_alloc(0x40); memset(cb, 0, 0x40);
    cb[1] = (u32)read_cb; cb[2] = (u32)close_cb; cb[3] = (u32)size_cb; cb[4] = (u32)&g_pkg;
    obj[0x88 / 4] = 0x10000 | 0x200000;                   /* readable | callback mode (lock sets 0x100000) */
    obj[0xe8 / 4] = (u32)cb;
    *(u32 *)rva2ptr(0xfd47c8) = (u32)obj;                  /* handle table slot 0 -> handle 1 */

    out("[emu] fwcore.cfx PE32 mapped at 0x10000000 ("); out_dec((int)image_size); out(" bytes of virtual image), ");
    out_dec(import_count); out(" FWLoader imports stubbed\n");
    out("[emu] device identity: vendor class "); out_dec(g_vendor_class);
    out(", model '"); out(g_model); out("', product '"); out(g_product); out("'\n");
    out("[emu] package: "); out(g_pkg_path); out(" ("); out_dec((int)pkgsz); out(" bytes)\n");

    /* self-test of the fake handle against the vendor's own handle API */
    memset(tmp, 0, sizeof tmp);
    r1 = lock_fn(1, 0x10000);
    r2 = read_fn(tmp, 12, 1);
    out("[emu] handle self-test: lock(1,0x10000)="); out_dec(r1);
    out(" read(buf,12,1)="); out_dec(r2);
    out(" magic="); out_hex(*(u32 *)tmp);
    r3 = unlock_fn(1);
    out(" unlock(1)="); out_decnl(r3);
    g_pkg.pos = 0; g_pkg.total = 0;

    sa.handler = segv_handler; sa.flags = 4 | 0x04000000; sa.restorer = sig_restorer; sa.mask[0] = sa.mask[1] = 0;
    sys(67, 11, (int)&sa, 0);

    if (g_install) install_vfs_hooks();
    out("[emu] calling fwcore VA 0x1075CBA0 (FPKG verifier), handle=1\n");
    iat_log_enabled = 0;
    ret = verify(1, &err);
    iat_log_enabled = 1;
    out("[emu] verify() returned "); out_decnl(ret);
    out("[emu] *err = "); out_hex((u32)err);
    out("[emu] package bytes read by the verifier = "); out_dec((int)g_pkg.total); out(" / "); out_decnl((int)pkgsz);
    if (ret) { out("[emu] RESULT: ACCEPTED (return value = package type "); out_dec(ret); out(")\n"); }
    else out("[emu] RESULT: REJECTED\n");
    if (g_install && ret) {
        int outv = 0, err2 = 0, r2;
        out("[emu] calling fwcore VA 0x1075D820 (entry installer), handle=1; cOS file API replaced by the fake flash VFS\n");
        r2 = installer(1, &outv, &err2);
        out("[emu] installer() returned "); out_decnl(r2);
        out("[emu] *out = "); out_decnl(outv);
        out("[emu] *err = "); out_hex((u32)err2);
        out("[emu] fake flash after install:\n");
        dump_flash();
    }
    sys(1, 0, 0, 0);
}

int c_main(int argc, char **argv)
{
    u32 stack_top;
    if (argc < 6) { out("usage: emu_fwcore <fwcore.pe> <pkg> <vendor_class> <model> <product> [install]\n"); return 2; }
    g_pe_path = argv[1]; g_pkg_path = argv[2];
    g_vendor_class = argv[3][0] - '0';
    g_model = argv[4]; g_product = argv[5];
    g_install = (argc >= 7 && argv[6][0] == 'i');
    stack_top = (u32)sys_mmap2((void *)0x70000000, 0x01000000, PROT_RW, MAP_PRIV_ANON | MAP_FIXED, -1, 0);
    if (stack_top != 0x70000000) { out("FATAL: stack mmap failed\n"); return 9; }
    switch_stack_impl(0x71000000 - 64, run);
    return 0;
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile(
        "mov (%esp), %eax\n"           /* argc */
        "lea 4(%esp), %edx\n"          /* argv */
        "and $-16, %esp\n"
        "push %edx\n"
        "push %eax\n"
        "call c_main\n"
        "mov %eax, %ebx\n"
        "mov $1, %eax\n"
        "int $0x80\n");
}
