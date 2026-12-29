/* B09-24 - Orion Networks A26, NOS 7.0.3.5(R0203.0032)
 * Entry-patch driver: linked into a SCRATCH COPY of the vendor `nos` ELF (MIPS32 BE, o32) and
 * run under qemu-mips with the firmware's own glibc.  It calls the vendor's unmodified
 * firmware-image gate fsFileValidCheck() with exactly the arguments fsImplWrite() passes for
 * a "*img" file, so the verdict printed is the vendor code's verdict.
 *
 * The original binary is never modified: make_drv.py copies it, overwrites OpenSSL hardware
 * engine functions (AEP/ATALLA/CSWIFT/... - unreachable on this switch) with this driver and
 * sets e_entry.  The driver itself uses no libc (raw Linux o32 syscalls).
 *
 * usage (inside the guest):  nos_drv <image> [<image> ...]   -> fsFileValidCheck verdicts
 *                           nos_drv --impl <image>           -> fsImplWrite("flash:/nos.img")
 *
 * In --impl mode the GOT slot of fsWrite() (the open/write/close helper fsImplWrite() calls
 * after the gate) is redirected to a hook that only reports the call, so nothing is written.
 */
typedef unsigned int u32;
typedef int s32;
typedef unsigned char u8;

#define FSVALID_CHECK  ((s32 (*)(s32, const void *, void **, s32 *))0x00f88470) /* fsFileValidCheck */
#define FSIMPLWRITE    ((s32 (*)(const char *, void *, s32, s32))0x00f88ee0)    /* fsImplWrite       */
#define SYSCRC32       ((u32 (*)(const void *, s32))0x00f919c0)                /* sysCrc32Get       */
#define FSFILEOPTGET   ((s32 (*)(const char *, s32, s32 *, void **))0x00f88120)  /* fsFileOptGet      */
#define GOT_FSWRITE    (*(volatile u32 *)0x01663ce8)                           /* GOT slot holding &fsWrite */
#define DBG_FS_FORMAT  (*(volatile s32 *)0x017fa340)                           /* bsp_debug_fs_format */
#define DBG_FS_IMPL    (*(volatile s32 *)0x017fa364)                           /* bsp_debug_fs_impl   */

static long sc(long n, long a, long b, long c)
{
    register long v0 asm("v0") = n;
    register long a0 asm("a0") = a;
    register long a1 asm("a1") = b;
    register long a2 asm("a2") = c;
    register long a3 asm("a3") = 0;
    asm volatile("syscall"
                 : "+r"(v0), "+r"(a3), "+r"(a0)
                 : "r"(a1), "r"(a2)
                 : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25",
                   "hi", "lo", "memory");
    return a3 ? -v0 : v0;
}

/* mmap(addr, len, prot, flags, const int *fd_off) - 5th/6th syscall word taken from *fd_off */
extern long sys_mmap(long addr, long len, long prot, long flags, const int *fd_off);
__asm__(".set noreorder\n"
        ".globl sys_mmap\n"
        "sys_mmap:\n"
        "  lw    $t0, 16($sp)\n"        /* 5th C argument: pointer to {fd, offset} */
        "  addiu $sp, $sp, -32\n"
        "  sw    $ra, 24($sp)\n"
        "  lw    $t1, 0($t0)\n"
        "  sw    $t1, 16($sp)\n"        /* syscall arg5 = fd                      */
        "  lw    $t1, 4($t0)\n"
        "  sw    $t1, 20($sp)\n"        /* syscall arg6 = offset                  */
        "  li    $v0, 4090\n"           /* __NR_mmap (o32)                        */
        "  syscall\n"
        "  beqz  $a3, 1f\n"
        "  nop\n"
        "  negu  $v0, $v0\n"
        "1:\n"
        "  lw    $ra, 24($sp)\n"
        "  addiu $sp, $sp, 32\n"
        "  jr    $ra\n"
        "  nop\n");

static char ob[2048];
static int on;
static void flush(void) { sc(4004, 1, (long)ob, on); on = 0; }
static void pc(char c) { ob[on++] = c; if (on > 1900) flush(); }
static void ps(const char *s) { while (*s) pc(*s++); }
static void pd(long v)
{
    char t[12]; int i = 0;
    if (v < 0) { pc('-'); v = -v; }
    if (!v) pc('0');
    while (v) { t[i++] = (char)('0' + v % 10); v /= 10; }
    while (i) pc(t[--i]);
}
static void px(u32 v)
{
    int i; ps("0x");
    for (i = 7; i >= 0; i--) pc("0123456789abcdef"[(v >> (i * 4)) & 15]);
}
static u32 be32(const u8 *b) { return ((u32)b[0] << 24) | ((u32)b[1] << 16) | ((u32)b[2] << 8) | b[3]; }

static u8 *load(const char *path, long *plen)
{
    long fd = sc(4005, (long)path, 0, 0);           /* open(path, O_RDONLY) */
    long sz, m; int fo[2];
    if (fd < 0) { ps("open("); ps(path); ps(") failed: "); pd(fd); pc('\n'); flush(); return 0; }
    sz = sc(4019, fd, 0, 2);                        /* lseek(fd, 0, SEEK_END) */
    fo[0] = (int)fd; fo[1] = 0;
    m = sys_mmap(0, (sz + 4095) & ~4095, 3, 2, fo); /* PROT_READ|PROT_WRITE, MAP_PRIVATE */
    sc(4006, fd, 0, 0);                             /* close(fd) */
    if (m < 0) { ps("mmap failed: "); pd(m); pc('\n'); flush(); return 0; }
    *plen = sz;
    return (u8 *)m;
}

static const char *verdict(s32 r)
{
    switch (r) {
    case 0:   return "ACCEPT (0)";
    case -33: return "REJECT -33 (magic string mismatch)";
    case -34: return "REJECT -34 (newer version exists)";
    case -31: return "REJECT -31 (invalid file / type)";
    case -42: return "REJECT -42 (length field > file size)";
    case -41: return "REJECT -41 (CRC error)";
    default:  return "REJECT (other)";
    }
}

static int hook_calls;
/* installed in the GOT slot of fsWrite(): reports instead of writing - proves the buffer
 * passed fsFileValidCheck() and reached the flash-file write layer */
static s32 hook_fsWrite(const char *path, const void *buf, s32 n, s32 opt)
{
    const u8 *b = buf; int i;
    hook_calls++;
    ps("  [HOOK fsWrite] flash file write reached: path="); ps(path);
    ps(" buf="); px((u32)buf); ps(" nByte="); pd(n); ps(" opt="); px((u32)opt); ps(" first16=");
    for (i = 0; i < 16; i++) { pc("0123456789abcdef"[b[i] >> 4]); pc("0123456789abcdef"[b[i] & 15]); }
    pc('\n');
    return n;
}

static void check(const char *path)
{
    long n; u8 *buf = load(path, &n); void *p, *fo; s32 len, r, co; u32 crc, fld; int i;
    if (!buf) return;
    co = 0; fo = 0;
    r = FSFILEOPTGET("flash:/nos.img", 1, &co, &fo);         /* rule lookup for the CLI/Web target name */
    if (r != 0 || !fo) { ps("fsFileOptGet failed: "); pd(r); pc('\n'); flush(); return; }
    ps("== "); ps(path); ps(" : size="); pd(n); ps("  name=");
    for (i = 0; i < 8 && buf[i]; i++) pc(buf[i]);
    ps("  magic@0x60=");
    for (i = 0; i < 15; i++) pc(buf[0x60 + i]);
    ps("  [0x0c]="); pd(be32(buf + 0x0c)); ps("  [0x10]="); px(fld = be32(buf + 0x10)); pc('\n');
    crc = SYSCRC32(buf + 0x100, n - 0x100);
    ps("   vendor sysCrc32Get(buf+0x100, size-0x100) = "); px(crc);
    ps(crc == fld ? "  == header field\n" : "  != header field (stale value)\n");
    /* fsImplWrite(): checkOpt = (opt & 4) ? fileOpt->flags[8] : 0; writeLocalFile() passes opt = -1 */
    co = ((const s32 *)fo)[2];
    ps("   fsFileOptGet(\"flash:/nos.img\", write): rule type="); pd(((const s32 *)fo)[0]);
    ps("  flags8="); px((u32)co); ps("  <- checkOpt used by fsImplWrite()\n");
    flush();
    p = buf; len = (s32)n;
    r = FSVALID_CHECK(co, fo, &p, &len);
    ps("   fsFileValidCheck(checkOpt="); px((u32)co); ps(", fileOpt, &buf, &len) = "); pd(r);
    ps("  -> "); ps(verdict(r)); pc('\n');
    flush();
}

static void impl_write(const char *path)
{
    long n; u8 *buf = load(path, &n); s32 r;
    if (!buf) return;
    ps("== fsImplWrite(\"flash:/nos.img\", <"); ps(path); ps(">, "); pd(n);
    ps(" bytes, opt=-1)   [GOT slot of fsWrite() -> hook]\n");
    flush();
    r = FSIMPLWRITE("flash:/nos.img", buf, (s32)n, -1); /* opt = -1, as passed by writeLocalFile() */
    ps("   fsImplWrite returned "); pd(r); ps("  -> ");
    if (hook_calls)
        ps("ACCEPT: image passed fsFileValidCheck and was passed to the flash file write (fsWrite calls: ");
    else
        ps("REJECT: fsFileValidCheck refused the image, fsWrite was never called (fsWrite calls: ");
    pd(hook_calls); ps(")\n");
    flush();
}

void drv_main(long *sp)
{
    long argc = sp[0]; char **argv = (char **)(sp + 1); long i;
    /* The driver is placed inside the executable's R+X segment: make its data pages writable. */
    if (sc(4125, (long)((u32)ob & ~4095u), 0x6000, 7) < 0) {    /* mprotect(..., PROT_RWX) */
        sc(4001, 99, 0, 0);
    }
    /* "-i" / "--impl": end-to-end fsImplWrite() mode */
    int impl = (argc > 2 && argv[1][0] == '-'
                && (argv[1][1] == 'i' || (argv[1][1] == '-' && argv[1][2] == 'i')));
    if (impl) GOT_FSWRITE = (u32)hook_fsWrite;
    DBG_FS_FORMAT = 1; DBG_FS_IMPL = 1;               /* enable the vendor's own fs debug prints */
    ps("B09-24 Orion A26 nos 7.0.3.5: vendor fsFileValidCheck / fsImplWrite under qemu-mips\n");
    for (i = impl ? 2 : 1; i < argc; i++) {
        if (impl) impl_write(argv[i]); else check(argv[i]);
    }
    flush();
    sc(4001, 0, 0, 0);                                /* exit(0) */
}

__asm__(".set noreorder\n"
        ".globl _start\n"
        "_start:\n"
        "  move  $a0, $sp\n"
        "  lui   $t9, %hi(drv_main)\n"
        "  addiu $t9, $t9, %lo(drv_main)\n"
        "  jr    $t9\n"
        "  nop\n");
