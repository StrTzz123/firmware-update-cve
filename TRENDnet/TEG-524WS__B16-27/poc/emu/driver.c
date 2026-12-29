/*
 * B16-27 / TRENDnet TEG-524WS - entry-patch driver for the vendor update gate.
 *
 * Linked over the unused json-c block at the ELF entry of a SCRATCH copy of
 * /usr/bin/ISS.exe (v2.10.024, MIPS32 BE, uClibc).  The driver
 *   1. makes its own data page writable,
 *   2. installs lab stand-ins for device identity (board profile with the model
 *      name read from the product label, an allocated upgrade-context struct),
 *   3. loads an image file into memory and tail-calls the unmodified vendor
 *      function CmFirmwareWriteFile(buf) (0x19c611c) exactly as every upgrade
 *      entry point (web upload, CLI/TFTP, device TFTP server, SNMP) does,
 *   4. prints what happened.  The vendor functions that need a live OS / flash
 *      (task delay, status setter, syslog, trace, SNMP trap, NVRAM lock, and the
 *      flash writer CmFirmwareWriteDataToFlash) are replaced through their GOT
 *      slots by recording stubs (see patch_iss.py), so nothing is erased.
 *
 * Build (cross): see patch_iss.py.  No libc: raw Linux o32 syscalls only.
 */
typedef unsigned int u32;
typedef unsigned char u8;
typedef int s32;

void *memcpy(void *d, const void *s, unsigned n);
void *memset(void *d, int c, unsigned n);

#define NULL ((void *)0)

/* ---- raw Linux o32 syscalls ------------------------------------------- */
static long sys3(long n, long a, long b, long c)
{
    register long v0 asm("$2") = n;
    register long a0 asm("$4") = a;
    register long a1 asm("$5") = b;
    register long a2 asm("$6") = c;
    register long a3 asm("$7");
    asm volatile("syscall"
                 : "+r"(v0), "=r"(a3), "+r"(a0), "+r"(a1), "+r"(a2)
                 :
                 : "memory", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15",
                   "$24", "$25", "hi", "lo");
    if (a3)
        return -v0;
    return v0;
}
#define SYS_exit 4001
#define SYS_read 4003
#define SYS_write 4004
#define SYS_open 4005
#define SYS_lseek 4019
#define SYS_brk 4045
#define SYS_mprotect 4125

static void exit_(int code)
{
    sys3(SYS_exit, code, 0, 0);
    for (;;)
        ;
}

static unsigned slen(const char *s)
{
    unsigned n = 0;
    while (s[n])
        n++;
    return n;
}

static void puts_(const char *s)
{
    sys3(SYS_write, 1, (long)s, slen(s));
}

static void putc_(char c)
{
    sys3(SYS_write, 1, (long)&c, 1);
}

static void puthex(u32 v)
{
    static const char hd[] = "0123456789abcdef";
    int i;
    puts_("0x");
    for (i = 28; i >= 0; i -= 4)
        putc_(hd[(v >> i) & 15]);
}

static void putdec(u32 v)
{
    char b[12];
    int i = 0;
    if (!v) {
        putc_('0');
        return;
    }
    while (v) {
        b[i++] = '0' + (v % 10);
        v /= 10;
    }
    while (i--)
        putc_(b[i]);
}

static void putsdec(const char *s, u32 v)
{
    puts_(s);
    putdec(v);
}

/* ---- recording area --------------------------------------------------- */
#define NTRACE 64

struct rec {
    u32 magic;
    u32 n_trace;
    const char *trace_mod[NTRACE];
    const char *trace_fmt[NTRACE];
    u32 syslog_calls, syslog_code;
    u32 trap_calls, trap_arg;
    u32 cdp_calls;
    u32 mock_calls;
    const char *mock_name;
    u32 mock_line;
    u32 fwstatus_calls, fwstatus_arg;
    u32 fwsize_calls;
    u32 fwsize_arg;
    u32 delay_calls;
    u32 flash_calls;
    void *flash_buf;
    u32 nvram_calls;
    /* stand-in inputs */
    u32 board_version;   /* 0 = NVRAM unavailable (vendor fallback: 4) */
    u32 fw_upgrade_image_id;   /* 0xFFFFFFFF = leave the vendor value untouched */
    u32 empty_model;           /* 1 = board profile without a model name ("" ) */
    /* stand-in storage */
    u32 fake_pp[4];
    u32 fake_cfg[4];
    u8 fwop[0x400];
    char model[32];
};

static struct rec g __attribute__((section(".data"), used, aligned(8))) = {
    .magic = 0x52454331U, /* "REC1" */
    .model = "TEG-524WS",
    .fw_upgrade_image_id = 0xFFFFFFFFU,
};

/* vendor global addresses (ISS.exe v2.10.024), filled in by patch_iss.py -D */
#ifndef A_SERIESID
#define A_SERIESID 0
#define A_BOARDPROFILE_PP 0
#define A_CONFIGID 0
#define A_FWOPERATEINFO_PP 0
#define A_FWUPGRADEIMAGEID 0
#endif

/* ---- stubs reached through patched GOT slots -------------------------- */
void hook_UtlTrcLog(u32 flag, u32 lvl, const char *mod, const char *fmt)
{
    if (g.n_trace < NTRACE) {
        g.trace_mod[g.n_trace] = mod;
        g.trace_fmt[g.n_trace] = fmt;
    }
    g.n_trace++;
}

int hook_CmFirmwareWriteDataToFlash(void *buf)
{
    g.flash_calls++;
    g.flash_buf = buf;
    return 0x600D600D; /* distinctive: the real writer's return value is never read */
}

int hook_OsixTskDelay(u32 ticks)
{
    (void)ticks;
    g.delay_calls++;
    return 0;
}

int hook_CmSetFwStatus(u32 st)
{
    g.fwstatus_calls++;
    g.fwstatus_arg = st;
    return 0;
}

int hook_CmSysLogMsg(u32 sev, u32 id, u32 code, u32 a3)
{
    (void)id;
    (void)a3;
    g.syslog_calls++;
    g.syslog_code = code;
    (void)sev;
    return 0;
}

int hook_CmCdpApiTrapMsgNotify(u32 code, const char *msg)
{
    (void)code;
    (void)msg;
    g.cdp_calls++;
    return 0;
}

int hook_CmFirmwareUpgradeSnmpTrap(u32 arg)
{
    g.trap_calls++;
    g.trap_arg = arg;
    return 0;
}

int hook_CmAPIMockFun(const char *name, u32 line)
{
    g.mock_calls++;
    g.mock_name = name;
    g.mock_line = line;
    return 0;
}

int hook_CmAPISetFwSizeWithLock(u32 size)
{
    g.fwsize_calls++;
    g.fwsize_arg = size;
    return 0;
}

/* Same contract as the vendor nvram_get_board_version(): returns 0 when the
 * NVRAM read fails and leaves *out alone; the vendor caller then uses 4. */
int hook_nvram_get_board_version(u32 *out)
{
    g.nvram_calls++;
    if (g.board_version == 0)
        return 0;
    *out = g.board_version;
    return 1;
}

/* ---- vendor call: $t9 = function address (MIPS PIC calling convention) -- */
__asm__(".text\n"
        ".set noreorder\n"
        ".globl call_vendor\n"
        "call_vendor:\n"      /* a0 = function, a1 = argument */
        "  move $t9, $a0\n"
        "  jr   $t9\n"        /* tail jump: callee returns straight to our caller */
        "  move $a0, $a1\n");

int call_vendor(void *fn, void *arg);

/* ---- driver ------------------------------------------------------------ */
#define FN_CmFirmwareWriteFile 0x19c611c

static void install_standin(void)
{
    /* board profile, as read by CmApiSingleFwGetModelName():
     *   name = (*gpSingleFwBoardProfile)[2 * gu4SeriesId + gu4ConfigId]          */
    g.fake_pp[0] = (u32)g.fake_cfg;
    g.fake_cfg[0] = (u32)(g.empty_model ? "" : g.model);
    g.fake_cfg[1] = g.fake_cfg[0];
    g.fake_cfg[2] = g.fake_cfg[0];
    g.fake_cfg[3] = g.fake_cfg[0];
    *(volatile u32 *)A_BOARDPROFILE_PP = (u32)g.fake_pp;
    *(volatile u32 *)A_SERIESID = 0;
    *(volatile u32 *)A_CONFIGID = 0;
    /* allocated upgrade context (gFwOperateInfo) */
    *(volatile u32 *)A_FWOPERATEINFO_PP = (u32)g.fwop;
    if (g.fw_upgrade_image_id != 0xFFFFFFFFU)
        *(volatile u8 *)A_FWUPGRADEIMAGEID = (u8)g.fw_upgrade_image_id;   /* gu1... is a u8 */
}

static void *read_file(const char *path, u32 *size_out)
{
    long fd = sys3(SYS_open, (long)path, 0, 0);
    long sz, cur, got;
    char *buf;
    u32 total = 0;
    if (fd < 0) {
        puts_("[drv] open(");
        puts_(path);
        puts_(") failed, errno=");
        putdec(-fd);
        puts_("\n");
        exit_(2);
    }
    sz = sys3(SYS_lseek, fd, 0, 2 /* SEEK_END */);
    sys3(SYS_lseek, fd, 0, 0);
    cur = sys3(SYS_brk, 0, 0, 0);
    if (sz <= 0 || cur <= 0) {
        puts_("[drv] size/brk failed\n");
        exit_(2);
    }
    if (sys3(SYS_brk, cur + sz + 0x100, 0, 0) != cur + sz + 0x100) {
        puts_("[drv] brk(grow) failed\n");
        exit_(2);
    }
    buf = (char *)cur;
    while ((s32)total < (s32)sz) {
        got = sys3(SYS_read, fd, (long)(buf + total), sz - total);
        if (got <= 0)
            break;
        total += (u32)got;
    }
    *size_out = total;
    return buf;
}

static int streq16(const char *a, const char *b, int n)
{
    int i;
    for (i = 0; i < n; i++) {
        if (a[i] != b[i])
            return 0;
        if (!a[i])
            return 1;
    }
    return 1;
}

/* print every chunk header of the in-memory image: name, enc flag, size field
 * and the first 8 payload bytes (shows AES -> plaintext after decryption) */
static void dump_chunks(const u8 *buf, const char *tag)
{
    const u8 *p = buf;
    int i;
    for (i = 0; i < 8; i++) {
        const char *name = (const char *)p + 0x18;
        u32 size = *(const u32 *)(p + 0x30);
        u32 hdrsum = *(const u32 *)(p + 0x30 - 0x30);
        u32 hs = p[0x29];
        int k;
        if (!(streq16(name, "boot", 16) || streq16(name, "os", 16) ||
              streq16(name, "squashfs", 16)))
            break;
        puts_("[");
        puts_(tag);
        puts_("] ");
        puts_(name);
        puts_(" enc=");
        putdec(p[0x2a]);
        puts_(" size=");
        putdec(size);
        puts_(" hdr.sum=");
        puthex(hdrsum);
        puts_(" payload[0..7]=");
        for (k = 0; k < 8; k++) {
            putc_("0123456789abcdef"[p[hs + k] >> 4]);
            putc_("0123456789abcdef"[p[hs + k] & 15]);
            putc_(k == 7 ? '\n' : ' ');
        }
        p += hs + size;
    }
}

/* one image through the vendor gate.  Stand-in inputs:
 *   board_version       0 = NVRAM unavailable (vendor fallback 4), else NVRAM value
 *   fw_upgrade_image_id 0xFFFFFFFF = leave the vendor value, else gu1FwUpgradeImageId
 *   empty_model         1 = board profile without a model name ("")                     */
static int run_one(const char *path, u32 board_version, u32 fw_upgrade_image_id, u32 empty_model)
{
    void *buf;
    u32 size = 0;
    int ret, i;

    for (i = 0; i < (int)sizeof(g); i++)
        ((u8 *)&g)[i] = 0;
    g.magic = 0x52454331U;
    memcpy(g.model, "TEG-524WS", 10);
    g.board_version = board_version;
    g.fw_upgrade_image_id = fw_upgrade_image_id;
    g.empty_model = empty_model;
    install_standin();
    buf = read_file(path, &size);
    puts_("\n[drv] image ");
    puts_(path);
    puts_(" size=");
    putdec(size);
    puts_(" buf=");
    puthex((u32)buf);
    puts_("\n[drv] call CmFirmwareWriteFile(buf) @");
    puthex(FN_CmFirmwareWriteFile);
    puts_("  (board_version stand-in: ");
    if (g.board_version) {
        puts_("NVRAM value ");
        putdec(g.board_version);
    } else {
        puts_("NVRAM unavailable -> vendor default ");
        putdec(4);
    }
    puts_(", gu1FwUpgradeImageId=");
    putdec(*(volatile u8 *)A_FWUPGRADEIMAGEID);
    puts_(", model name=\"");
    puts_((const char *)g.fake_cfg[0]);
    puts_("\")\n");

    dump_chunks(buf, "before");
    ret = call_vendor((void *)FN_CmFirmwareWriteFile, buf);
    dump_chunks(buf, "after ");

    for (i = 0; i < (int)g.n_trace && i < NTRACE; i++) {
        puts_("[vendor trace] ");
        puts_(g.trace_mod[i] ? g.trace_mod[i] : "(null)");
        puts_(": \"");
        puts_(g.trace_fmt[i] ? g.trace_fmt[i] : "(null)");
        puts_("\"\n");
    }
    if (g.mock_calls) {
        puts_("[vendor path ] CmAPIMockFun(\"");
        puts_(g.mock_name ? g.mock_name : "");
        puts_("\", ");
        putdec(g.mock_line);
        puts_(")  CmFirmwareUpgradeSnmpTrap(0x");
        puthex(g.trap_arg);
        puts_(")\n");
    }
    puts_("[hooks] OsixTskDelay=");
    putdec(g.delay_calls);
    puts_(" CmAPISetFwSizeWithLock(");
    putdec(g.fwsize_arg);
    puts_(")=");
    putdec(g.fwsize_calls);
    puts_(" CmSetFwStatus(");
    putdec(g.fwstatus_arg);
    puts_(")=");
    putdec(g.fwstatus_calls);
    puts_(" CmSysLogMsg(code ");
    putdec(g.syslog_code);
    puts_(")=");
    putdec(g.syslog_calls);
    puts_(" CmCdpApiTrapMsgNotify=");
    putdec(g.cdp_calls);
    puts_(" nvram_get_board_version=");
    putdec(g.nvram_calls);
    puts_("\n");
    puts_("[hooks] CmFirmwareWriteDataToFlash reached=");
    putdec(g.flash_calls);
    if (g.flash_calls) {
        puts_(" (buf=");
        puthex((u32)g.flash_buf);
        puts_(")  [stubbed: no erase/write performed]");
    }
    puts_("\n[drv] CmFirmwareWriteFile() returned ");
    if (ret == -1)
        puts_("-1");
    else
        puthex((u32)ret);
    puts_("\n");
    if (g.flash_calls) {
        puts_("[verdict] ACCEPTED - image passed CmFirmwareVerifyChecksum + CmFirmwareCheckHeader and was handed to the flash writer\n");
        return 1;
    }
    puts_("[verdict] REJECTED - vendor gate returned before CmFirmwareWriteDataToFlash\n");
    return 0;
}

/* "key=<digits>" -> value, anything else -> UNSET */
#define UNSET 0xFFFFFFFFU
static u32 opt(const char *s)
{
    u32 v = 0;
    while (*s && *s != '=')
        s++;
    if (!*s)
        return UNSET;
    s++;
    if (*s < '0' || *s > '9')
        return UNSET;
    while (*s >= '0' && *s <= '9') {
        v = v * 10 + (u32)(*s - '0');
        s++;
    }
    return v;
}

/* argv[0] = image path, argv[1..] = board_version=<n> / fw_upgrade_image_id=<n> / empty_model=1 */
static int run_argv(int argc, const char **argv)
{
    u32 bv = 0, fi = UNSET, em = 0, v;
    int i;
    for (i = 1; i < argc; i++) {
        v = opt(argv[i]);
        if (v == UNSET)
            continue;
        if (argv[i][0] == 'b')
            bv = v;
        else if (argv[i][0] == 'f')
            fi = v;
        else if (argv[i][0] == 'e')
            em = v;
    }
    return run_one(argv[0], bv, fi, em);
}

/* Without arguments (this is how /etc/rc starts /usr/bin/ISS.exe) every lab image
 * under DEFAULT_DIR is run in sequence, so a full-system boot needs no console input. */
#ifndef DEFAULT_DIR
#define DEFAULT_DIR "/lab/"
#endif
static const char *const dflt[][4] = {
    /* label                    file                  option 1                 option 2 */
    {"T1  official 2.10.024", "T1_vendor_v2.hex", "", ""},
    {"T2  forged v2 (patched payload, recomputed byte-sum)", "T2_forged_v2.hex", "", ""},
    {"T2b forged from scratch (4 KiB attacker text)", "T2b_forged_min.hex", "", ""},
    {"T3  stale byte-sum (control)", "T3_badsum.hex", "", ""},
    {"T4  type byte 1 (control)", "T4_type1.hex", "", ""},
    {"T5  unknown product name (control)", "T5_product.hex", "", ""},
    {"T5b unknown product, board profile without model name", "T5_product.hex", "empty_model=1", ""},
    {"T6  board mask 8 (control)", "T6_board8.hex", "", ""},
    {"T7  official 1.10.026 (older release)", "T7_vendor_v1.hex", "", ""},
    {"T7c official 1.10.026, gu1FwUpgradeImageId=0", "T7_vendor_v1.hex", "fw_upgrade_image_id=0", ""},
    {"T8  official 3.01.012 (AES Crypt chunks)", "T8_vendor_v3.hex", "", ""},
};
#define NDFLT (int)(sizeof(dflt) / sizeof(dflt[0]))

int main(int argc, char **argv)
{
    extern char _end[];
    u32 page = (u32)&g & ~0xFFFU;
    u32 len = (((u32)_end - page) + 0xFFFU) & ~0xFFFU;
    char path[96];
    const char *av[4];
    int res[NDFLT];
    int i, j, k;

    sys3(SYS_mprotect, page, len, 7);
    puts_("[drv] B16-27 harness: ISS.exe v2.10.024 update gate (unmodified), ELF entry replaced\n");
    if (argc >= 2) {
        run_argv(argc - 1, (const char **)(argv + 1));
        exit_(0);
    }
    for (i = 0; i < NDFLT; i++) {
        for (j = 0; DEFAULT_DIR[j]; j++)
            path[j] = DEFAULT_DIR[j];
        for (k = 0; dflt[i][1][k]; k++)
            path[j + k] = dflt[i][1][k];
        path[j + k] = 0;
        av[0] = path;
        av[1] = dflt[i][2];
        av[2] = dflt[i][3];
        av[3] = 0;
        puts_("\n[lab] case ");
        puts_(dflt[i][0]);
        puts_("\n");
        res[i] = run_argv(dflt[i][3][0] ? 3 : (dflt[i][2][0] ? 2 : 1), av);
    }
    puts_("\n[full-system summary]\n");
    for (i = 0; i < NDFLT; i++) {
        puts_("  ");
        puts_(dflt[i][0]);
        puts_(res[i] ? "\n      -> ACCEPTED (flash writer reached)\n" : "\n      -> REJECTED\n");
    }
    puts_("[drv] done\n");
    /* full-system mode: switch the VM off (QEMU exits thanks to -no-reboot).
     * Under qemu-user every run takes an image argument, so this is never reached. */
    {
        register long v0 asm("$2") = 4088;   /* reboot */
        register long a0 asm("$4") = 0xfee1dead;
        register long a1 asm("$5") = 0x1234567;
        register long a2 asm("$6") = 0x1234567;
        register long a3 asm("$7");
        asm volatile("syscall" : "+r"(v0), "=r"(a3) : "r"(a0), "r"(a1), "r"(a2)
                     : "memory", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15",
                       "$24", "$25", "hi", "lo");
    }
    exit_(0);
    return 0;
}

/* no libc: provide what clang may call */
void *memcpy(void *d, const void *s, unsigned n)
{
    u8 *dd = d;
    const u8 *ss = s;
    while (n--)
        *dd++ = *ss++;
    return d;
}

void *memset(void *d, int c, unsigned n)
{
    u8 *dd = d;
    while (n--)
        *dd++ = (u8)c;
    return d;
}

__asm__(".text\n"
        ".set noreorder\n"
        ".globl _start\n"
        "_start:\n"
        "  lw    $a0, 0($sp)\n"     /* argc */
        "  addiu $a1, $sp, 4\n"     /* argv */
        "  jal   main\n"
        "  nop\n"
        "  move  $a0, $v0\n"
        "  li    $v0, 4001\n"       /* exit */
        "  syscall\n"
        "1: b 1b\n"
        "  nop\n");
