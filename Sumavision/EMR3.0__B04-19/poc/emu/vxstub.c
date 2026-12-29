/*
 * vxstub.c - minimal VxWorks 5.5.1 service shim for the Sumavision EMR3.0 update
 * service TaskUpdata (firmware B04-19, TCP port 22).
 *
 * What runs here: the unmodified vendor image (VxWorks_V3039/vxWorks, ELF32 ARM
 * little endian, VxWorks 5.5.1) is mapped at its link addresses and the machine
 * code of TaskUpdata (0x20193258-0x20193df0) is executed under qemu-arm user mode.
 * The vendor's own bzero / sprintf / sscanf / strlen / strcpy code runs unmodified.
 *
 * What is emulated by this shim (NOT vendor code): the VxWorks kernel, socket and
 * NOR flash services that TaskUpdata calls.  The callee pointers in TaskUpdata's
 * literal pool (0x20193df0-0x20193efc) are redirected to the functions below; each
 * patched word is first checked to hold exactly the address of the named vendor
 * symbol (apply_patch aborts the run otherwise).
 *   socket / bind / listen / accept / recv / send / close
 *                          -> Linux syscalls: a real TCP socket on the host stack
 *   s29glSectorErase / s29glWrite
 *                          -> RAM model of an S29GL NOR part at 0x10000000
 *                             (erase sets a 128 KiB sector to 0xFF, write programs a half-word)
 *   Reboot                 -> dump the emulated flash, print a summary, exit
 * Log lines end with "ret=<address>": the vendor instruction in TaskUpdata that the call returns to.
 *   taskDelay / semBCreate / msgQCreate / semTake / msgQSend / msgQReceive
 *   OSSecGet / printf / perror
 *                          -> logging stubs (taskDelay sleeps ticks/60 seconds)
 *   symFindByName          -> lookup in the symbol table of the vendor ELF
 *
 * Build (clang + lld on the host, no target sysroot needed):
 *   clang --target=arm-linux-gnueabi -march=armv5te -O1 -nostdlib -fno-builtin \
 *         -fno-stack-protector -fno-pie -static -fuse-ld=lld -Wl,--build-id=none \
 *         -o vxstub.elf vxstub.c
 * Run (run_emu.sh; a private network namespace allows an unprivileged bind of TCP port 22):
 *   unshare -Urn bash -c 'ip link set lo up; qemu-arm ./vxstub.elf <vxWorks ELF> <connections> <flash dump>'
 * Arguments: 1 = path of the vendor vxWorks ELF, 2 = number of connections to serve
 *            (the shim exits when the vendor code calls accept() again after that many
 *            connections), 3 = path of the flash dump written at Reboot().
 */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;
typedef long slong;
typedef unsigned long ulong;
typedef __SIZE_TYPE__ size_t;
typedef __builtin_va_list va_list;
#define va_start(ap, last) __builtin_va_start(ap, last)
#define va_arg(ap, type) __builtin_va_arg(ap, type)
#define va_end(ap) __builtin_va_end(ap)
#define NULL ((void *)0)
/* Return address of the vendor call site (TaskUpdata calls through "mov lr, pc; mov pc, rX"). */
#define CALLER ((u32)(size_t)__builtin_return_address(0))

#define SYS_exit 1
#define SYS_read 3
#define SYS_write 4
#define SYS_open 5
#define SYS_close 6
#define SYS_lseek 19
#define SYS_nanosleep 162   /* syscall numbers verified against qemu-arm -strace (ARM EABI) */
#define SYS_poll 168
#define SYS_mmap2 192
#define SYS_socket 281
#define SYS_bind 282
#define SYS_listen 284
#define SYS_accept 285
#define SYS_send 289
#define SYS_recv 291
#define SYS_clock_gettime 403

#define O_RDONLY 0
#define O_WRONLY 1
#define O_CREAT 0x40
#define O_TRUNC 0x200
#define SEEK_SET 0
#define PROT_READ 1
#define PROT_WRITE 2
#define PROT_EXEC 4
#define MAP_PRIVATE 0x02
#define MAP_FIXED 0x10
#define MAP_ANONYMOUS 0x20
#define POLLIN 1
#define CLOCK_MONOTONIC 1
#define MSG_NOSIGNAL 0x4000

struct k_timespec { slong tv_sec; slong tv_nsec; };
struct k_pollfd { int fd; short events; short revents; };
struct k_sockaddr_in { u16 sin_family; u16 sin_port; u32 sin_addr; u8 sin_zero[8]; };

static slong sys_call(slong nr, slong a, slong b, slong c, slong d, slong e, slong f)
{
    register slong r0 __asm__("r0") = a;
    register slong r1 __asm__("r1") = b;
    register slong r2 __asm__("r2") = c;
    register slong r3 __asm__("r3") = d;
    register slong r4 __asm__("r4") = e;
    register slong r5 __asm__("r5") = f;
    register slong r7 __asm__("r7") = nr;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7)
                     : "memory", "cc");
    return r0;
}

static slong sys_read(int fd, void *buf, u32 n) { return sys_call(SYS_read, fd, (slong)buf, n, 0, 0, 0); }
static slong sys_write(int fd, const void *buf, u32 n) { return sys_call(SYS_write, fd, (slong)buf, n, 0, 0, 0); }
static slong sys_lseek(int fd, u32 off, int whence) { return sys_call(SYS_lseek, fd, off, whence, 0, 0, 0); }

static void exit_now(int code)
{
    sys_call(SYS_exit, code, 0, 0, 0, 0, 0);
    for (;;) { }
}

void *memcpy(void *d, const void *s, size_t n)
{
    u8 *p = d; const u8 *q = s;
    while (n) { *p = *q; p++; q++; n--; }
    return d;
}

void *memset(void *d, int c, size_t n)
{
    u8 *p = d;
    while (n) { *p = (u8)c; p++; n--; }
    return d;
}

size_t strlen(const char *s)
{
    size_t n = 0;
    while (s[n]) n++;
    return n;
}

int strcmp(const char *a, const char *b)
{
    while (*a && *a == *b) { a++; b++; }
    return (int)(u8)*a - (int)(u8)*b;
}

static u32 rd32(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] * 256u) | ((u32)p[2] * 65536u) | ((u32)p[3] * 16777216u);
}

static u32 rd16(const u8 *p)
{
    return (u32)p[0] | ((u32)p[1] * 256u);
}

static void put_ch(char *b, u32 *n, u32 cap, char c)
{
    if (cap > *n + 1) b[*n] = c;
    (*n)++;
}

static void put_uint(char *b, u32 *n, u32 cap, u32 v, u32 base, int width, char pad, int neg)
{
    char tmp[16];
    int k = 0;
    if (v == 0) tmp[k++] = '0';
    while (v) {
        u32 d = v % base;
        tmp[k++] = (char)(10u > d ? '0' + d : 'a' + d - 10u);
        v /= base;
    }
    if (neg) put_ch(b, n, cap, '-');
    while (width > k) { put_ch(b, n, cap, pad); width--; }
    while (k) put_ch(b, n, cap, tmp[--k]);
}

/* printf subset used by the log lines: %d %u %x %s %c %% with an optional 0-padded width */
static void vfmt(char *b, u32 cap, const char *fmt, va_list ap)
{
    u32 n = 0;
    while (*fmt) {
        if (*fmt != '%') { put_ch(b, &n, cap, *fmt++); continue; }
        fmt++;
        {
            char pad = ' ';
            int width = 0;
            int is_long = 0;
            char c;
            if (*fmt == '0') { pad = '0'; fmt++; }
            while (*fmt >= '0' && *fmt <= '9') { width = width * 10 + (*fmt - '0'); fmt++; }
            if (*fmt == 'l') { is_long = 1; fmt++; }
            c = *fmt++;
            if (c == 'd') {
                slong sv = is_long ? va_arg(ap, slong) : (slong)va_arg(ap, int);
                if (0 > sv) put_uint(b, &n, cap, (u32)(-sv), 10, width, pad, 1);
                else put_uint(b, &n, cap, (u32)sv, 10, width, pad, 0);
            } else if (c == 'u') {
                u32 v = is_long ? (u32)va_arg(ap, ulong) : (u32)va_arg(ap, unsigned int);
                put_uint(b, &n, cap, v, 10, width, pad, 0);
            } else if (c == 'x') {
                u32 v = is_long ? (u32)va_arg(ap, ulong) : (u32)va_arg(ap, unsigned int);
                put_uint(b, &n, cap, v, 16, width, pad, 0);
            } else if (c == 's') {
                const char *s = va_arg(ap, const char *);
                if (!s) s = "(null)";
                while (*s) put_ch(b, &n, cap, *s++);
            } else if (c == 'c') {
                put_ch(b, &n, cap, (char)va_arg(ap, int));
            } else if (c == '%') {
                put_ch(b, &n, cap, '%');
            } else {
                put_ch(b, &n, cap, '?');
            }
        }
    }
    b[cap > n ? n : cap - 1] = 0;
}

static char logbuf[2048];

static void logf(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    vfmt(logbuf, sizeof(logbuf), fmt, ap);
    va_end(ap);
    sys_write(1, logbuf, (u32)strlen(logbuf));
}

static char escbuf[600];

static void escape(const u8 *p, u32 n, u32 max)
{
    static const char hx[] = "0123456789abcdef";
    u32 i, o = 0;
    for (i = 0; n > i && max > i && sizeof(escbuf) - 8 > o; i++) {
        u8 c = p[i];
        if (c == '\n') { escbuf[o++] = '\\'; escbuf[o++] = 'n'; }
        else if (c == '\r') { escbuf[o++] = '\\'; escbuf[o++] = 'r'; }
        else if (c == '\t') { escbuf[o++] = '\\'; escbuf[o++] = 't'; }
        else if (c == '"') { escbuf[o++] = '\\'; escbuf[o++] = '"'; }
        else if (c == '\\') { escbuf[o++] = '\\'; escbuf[o++] = '\\'; }
        else if (c >= 32 && 127 > c) { escbuf[o++] = (char)c; }
        else {
            escbuf[o++] = '\\';
            escbuf[o++] = 'x';
            escbuf[o++] = hx[c >> 4];
            escbuf[o++] = hx[c & 15];
        }
    }
    if (n > max) { escbuf[o++] = '.'; escbuf[o++] = '.'; escbuf[o++] = '.'; }
    escbuf[o] = 0;
}

#define FLASH_BASE 0x10000000u
#define FLASH_SIZE 0x00100000u   /* loader sector (0x10000000) + the 7 main OS sectors TaskUpdata erases (0x10020000-0x100fffff) */
#define SECTOR_SZ 0x00020000u
#define TASK_UPDATA 0x20193258u

static int max_conn = 1;
static int conn_count;
static const char *dump_path = "flash.bin";
static u32 erase_count, write_count, wr_lo = 0xffffffffu, wr_hi;
static u8 symbuf[0x28000];
static char strbuf[0x18000];
static u32 symcount;

struct elf_sym { u32 st_name; u32 st_value; u32 st_size; u8 st_info; u8 st_other; u16 st_shndx; };

static int sym_lookup(const char *name, u32 *value)
{
    u32 i;
    for (i = 0; symcount > i; i++) {
        const struct elf_sym *s = (const struct elf_sym *)(symbuf + i * 16);
        if (strcmp(strbuf + s->st_name, name) == 0) {
            if (value) *value = s->st_value;
            return 0;
        }
    }
    return -1;
}

/* ---- VxWorks kernel / socket / NOR flash services: the shim ---- */

int stub_msgQCreate(int maxMsgs, int maxMsgLen, int options)
{
    logf("[vx] msgQCreate(maxMsgs=%d, maxMsgLen=%d, options=%d) = 0x1001\n", maxMsgs, maxMsgLen, options);
    return 0x1001;
}

int stub_semBCreate(int options, int initialState)
{
    logf("[vx] semBCreate(options=%d, initialState=%d) = 0x2001\n", options, initialState);
    return 0x2001;
}

int stub_printf(const char *fmt, ...)
{
    char b[1024];
    va_list ap;
    va_start(ap, fmt);
    vfmt(b, sizeof(b), fmt, ap);
    va_end(ap);
    if (b[0]) logf("[console] %s", b);
    return 0;
}

int stub_perror(const char *s)
{
    logf("[console] %s: Unknown error\n", s);
    return 0;
}

int stub_socket(int domain, int type, int protocol)
{
    slong fd = sys_call(SYS_socket, domain, type, protocol, 0, 0, 0);
    logf("[net] socket(domain=%d, type=%d, protocol=%d) = %d  ret=0x%08x\n", domain, type, protocol, (int)fd, CALLER);
    return (int)fd;
}

int stub_bind(int fd, void *addr, int len)
{
    const u8 *p = (const u8 *)addr;
    struct k_sockaddr_in sa;
    u32 raw_port = rd16(p + 2);
    u32 port = ((raw_port & 0xff) * 256u) + (raw_port >> 8);
    slong r;
    memset(&sa, 0, sizeof(sa));
    sa.sin_family = (u16)p[1];
    sa.sin_port = (u16)raw_port;
    sa.sin_addr = rd32(p + 4);
    r = sys_call(SYS_bind, fd, (slong)&sa, 16, 0, 0, 0);
    logf("[net] bind(fd=%d, sin_len=%d sin_family=%d sin_port=%d (0x%04x) sin_addr=%d.%d.%d.%d) = %d  ret=0x%08x\n",
         fd, (int)p[0], (int)p[1], (int)port, (int)raw_port,
         (int)p[4], (int)p[5], (int)p[6], (int)p[7], (int)r, CALLER);
    return (int)r;
}

int stub_listen(int fd, int backlog)
{
    slong r = sys_call(SYS_listen, fd, backlog, 0, 0, 0, 0);
    logf("[net] listen(fd=%d, backlog=%d) = %d  ret=0x%08x\n", fd, backlog, (int)r, CALLER);
    return (int)r;
}

int stub_symFindByName(void *symTbl, const char *name, int *pValue, int *pType)
{
    u32 value = 0;
    if (sym_lookup(name, &value) == 0) {
        if (pValue) *pValue = (int)value;
        if (pType) *pType = 2;
        logf("[vx] symFindByName(symTbl=0x%08x, \"%s\") = 0  value=0x%08x\n", (u32)(size_t)symTbl, name, value);
        return 0;
    }
    logf("[vx] symFindByName(symTbl=0x%08x, \"%s\") = -1  (not in the kernel image symbol table)\n",
         (u32)(size_t)symTbl, name);
    return -1;
}

int stub_accept(int fd, void *peer, int *pLen)
{
    struct k_pollfd pfd;
    struct k_sockaddr_in sa;
    int len = 16;
    slong nfd;
    if (conn_count >= max_conn) {
        logf("[harness] vendor code is back in accept() after %d connection(s); no QEMU process is left behind - exiting\n",
             conn_count);
        exit_now(0);
    }
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    if (sys_call(SYS_poll, (slong)&pfd, 1, 60000, 0, 0, 0) == 0) {
        logf("[harness] accept() timed out after 60 s\n");
        exit_now(3);
    }
    memset(&sa, 0, sizeof(sa));
    nfd = sys_call(SYS_accept, fd, (slong)&sa, (slong)&len, 0, 0, 0);
    conn_count++;
    logf("[net] accept(fd=%d) = %d  peer=%d.%d.%d.%d:%d  ret=0x%08x\n", fd, (int)nfd,
         (int)(sa.sin_addr & 0xff), (int)((sa.sin_addr >> 8) & 0xff),
         (int)((sa.sin_addr >> 16) & 0xff), (int)(sa.sin_addr >> 24),
         (int)(((sa.sin_port & 0xff) * 256u) + (sa.sin_port >> 8)), CALLER);
    if (peer) {
        u8 *q = (u8 *)peer;
        memset(q, 0, 16);
        q[0] = 16;
        q[1] = 2;
        q[2] = (u8)(sa.sin_port & 0xff);
        q[3] = (u8)(sa.sin_port >> 8);
        q[4] = (u8)(sa.sin_addr & 0xff);
        q[5] = (u8)((sa.sin_addr >> 8) & 0xff);
        q[6] = (u8)((sa.sin_addr >> 16) & 0xff);
        q[7] = (u8)(sa.sin_addr >> 24);
    }
    if (pLen) *pLen = 16;
    return (int)nfd;
}

int stub_OSSecGet(void)
{
    struct k_timespec ts;
    ts.tv_sec = 0;
    ts.tv_nsec = 0;
    sys_call(SYS_clock_gettime, CLOCK_MONOTONIC, (slong)&ts, 0, 0, 0, 0);
    return (int)ts.tv_sec;
}

int stub_taskDelay(int ticks)
{
    struct k_timespec ts;
    ts.tv_sec = ticks / 60;
    ts.tv_nsec = (ticks % 60) * 16666667L;
    logf("[vx] taskDelay(%d ticks)\n", ticks);
    sys_call(SYS_nanosleep, (slong)&ts, 0, 0, 0, 0, 0);
    return 0;
}

int stub_recv(int fd, void *buf, int len, int flags)
{
    struct k_pollfd pfd;
    slong n;
    pfd.fd = fd;
    pfd.events = POLLIN;
    pfd.revents = 0;
    if (sys_call(SYS_poll, (slong)&pfd, 1, 30000, 0, 0, 0) == 0) {
        logf("[harness] recv() timed out after 30 s\n");
        exit_now(4);
    }
    n = sys_call(SYS_recv, fd, (slong)buf, len, flags, 0, 0);
    logf("[net] recv(fd=%d, buf=0x%08x, len=%d) = %d", fd, (u32)(size_t)buf, len, (int)n);
    if (n > 0) {
        escape((const u8 *)buf, (u32)n, 64);
        logf("  \"%s\"", escbuf);
    }
    logf("  ret=0x%08x\n", CALLER);
    return (int)n;
}

int stub_send(int fd, const void *buf, int len, int flags)
{
    /* MSG_NOSIGNAL: a closed peer must not kill the emulated task */
    slong n = sys_call(SYS_send, fd, (slong)buf, len, flags | MSG_NOSIGNAL, 0, 0);
    escape((const u8 *)buf, (u32)len, 64);
    logf("[net] send(fd=%d, len=%d) = %d  \"%s\"  ret=0x%08x\n", fd, len, (int)n, escbuf, CALLER);
    return (int)n;
}

int stub_close(int fd)
{
    slong r = sys_call(SYS_close, fd, 0, 0, 0, 0, 0);
    logf("[net] close(fd=%d) = %d  ret=0x%08x\n", fd, (int)r, CALLER);
    return (int)r;
}

int stub_semTake(int semId, int timeout)
{
    logf("[vx] semTake(semId=0x%x, timeout=%d) = 0\n", semId, timeout);
    return 0;
}

int stub_msgQSend(int qid, void *buf, int nBytes, int timeout, int priority)
{
    logf("[vx] msgQSend(qid=0x%x, nBytes=%d, timeout=%d, priority=%d) = 0\n", qid, nBytes, timeout, priority);
    return 0;
}

int stub_msgQReceive(int qid, void *buf, int maxNBytes, int timeout)
{
    logf("[vx] msgQReceive(qid=0x%x, maxNBytes=%d, timeout=%d) = 0\n", qid, maxNBytes, timeout);
    return 0;
}

int stub_s29glSectorErase(u32 addr)
{
    if (addr < FLASH_BASE || addr + SECTOR_SZ > FLASH_BASE + FLASH_SIZE || (addr & (SECTOR_SZ - 1)) != 0) {
        logf("[flash] s29glSectorErase(0x%08x) = -1  (outside the emulated flash)  ret=0x%08x\n", addr, CALLER);
        return -1;
    }
    memset((void *)(size_t)addr, 0xff, SECTOR_SZ);
    erase_count++;
    logf("[flash] s29glSectorErase(0x%08x) = 0   128 KiB sector set to 0xFF  ret=0x%08x\n", addr, CALLER);
    return 0;
}

int stub_s29glWrite(u32 addr, u16 data)
{
    if (addr < FLASH_BASE || addr + 2 > FLASH_BASE + FLASH_SIZE) {
        logf("[flash] s29glWrite(0x%08x, 0x%04x) = -1  (outside the emulated flash)  ret=0x%08x\n", addr, (u32)data, CALLER);
        return -1;
    }
    *(volatile u16 *)(size_t)addr = data;
    if (addr < wr_lo) wr_lo = addr;
    if (addr + 2 > wr_hi) wr_hi = addr + 2;
    if (write_count == 0)
        logf("[flash] s29glWrite(0x%08x, 0x%04x) = 0   (first half-word; one call per 2 bytes)  ret=0x%08x\n",
             addr, (u32)data, CALLER);
    write_count++;
    return 0;
}

void stub_Reboot(void)
{
    u32 i, j, sectors = FLASH_SIZE / SECTOR_SZ;
    u32 caller = CALLER;
    int fd;
    logf("[reboot] Reboot() called from vendor code at 0x%08x\n", caller);
    logf("[flash] total: %d sector erase(s), %d half-word write(s), written range 0x%08x-0x%08x (%d bytes)\n",
         (int)erase_count, (int)write_count, wr_lo, wr_hi,
         (int)(write_count ? wr_hi - wr_lo : 0));
    for (i = 0; sectors > i; i++) {
        u32 base = FLASH_BASE + i * SECTOR_SZ;
        u32 nz = 0;
        const u8 *p = (const u8 *)(size_t)base;
        for (j = 0; SECTOR_SZ > j; j++) if (p[j] != 0xff) nz++;
        logf("[flash] 0x%08x-0x%08x: %d byte(s) != 0xFF", base, base + SECTOR_SZ - 1, (int)nz);
        if (nz)
            logf("  first 16: %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x %02x",
                 p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], p[12], p[13], p[14], p[15]);
        logf("\n");
    }
    fd = (int)sys_call(SYS_open, (slong)dump_path, O_WRONLY | O_CREAT | O_TRUNC, 0666, 0, 0, 0);
    if (0 > fd) {
        logf("[flash] cannot write %s\n", dump_path);
        exit_now(5);
    }
    sys_write(fd, (const void *)(size_t)FLASH_BASE, FLASH_SIZE);
    sys_call(SYS_close, fd, 0, 0, 0, 0, 0);
    logf("[flash] emulated flash 0x%08x-0x%08x (0x%x bytes) written to %s\n",
         FLASH_BASE, FLASH_BASE + FLASH_SIZE - 1, FLASH_SIZE, dump_path);
    exit_now(0);
}

/* ---- image loader, literal pool redirection, entry ---- */

static void read_at(int fd, void *buf, u32 n, u32 off)
{
    u8 *p = (u8 *)buf;
    u32 got = 0;
    if (sys_lseek(fd, off, SEEK_SET) == -1) {
        logf("[harness] lseek failed\n");
        exit_now(2);
    }
    while (n > got) {
        slong r = sys_read(fd, p + got, n - got);
        if (0 >= r) {
            logf("[harness] short read at 0x%x\n", off + got);
            exit_now(2);
        }
        got += (u32)r;
    }
}

static void load_image(const char *path)
{
    u8 eh[52], ph[32], sh[40];
    u32 phoff, shoff, i, lo, hi;
    u32 phentsize, phnum, shentsize, shnum;
    int fd = (int)sys_call(SYS_open, (slong)path, O_RDONLY, 0, 0, 0, 0);
    if (0 > fd) {
        logf("[harness] cannot open %s\n", path);
        exit_now(2);
    }
    read_at(fd, eh, 52, 0);
    phoff = rd32(eh + 28);
    phentsize = rd16(eh + 42);
    phnum = rd16(eh + 44);
    shoff = rd32(eh + 32);
    shentsize = rd16(eh + 46);
    shnum = rd16(eh + 48);
    /* one anonymous mapping for the whole image range (the .bss tail is zero-filled) */
    lo = 0xffffffffu;
    hi = 0;
    for (i = 0; phnum > i; i++) {
        u32 vaddr, memsz;
        read_at(fd, ph, 32, phoff + i * phentsize);
        if (rd32(ph) != 1) continue;
        vaddr = rd32(ph + 8);
        memsz = rd32(ph + 20);
        if (lo > vaddr) lo = vaddr;
        if (vaddr + memsz > hi) hi = vaddr + memsz;
    }
    lo = lo & 0xfffff000u;
    hi = (hi + 0xfffu) & 0xfffff000u;
    if (sys_call(SYS_mmap2, lo, hi - lo, PROT_READ | PROT_WRITE | PROT_EXEC,
                 MAP_PRIVATE | MAP_FIXED | MAP_ANONYMOUS, -1, 0) != (slong)lo) {
        logf("[harness] mmap(0x%08x, 0x%x) failed\n", lo, hi - lo);
        exit_now(2);
    }
    for (i = 0; phnum > i; i++) {
        u32 type, off, vaddr, filesz, memsz;
        read_at(fd, ph, 32, phoff + i * phentsize);
        type = rd32(ph);
        off = rd32(ph + 4);
        vaddr = rd32(ph + 8);
        filesz = rd32(ph + 16);
        memsz = rd32(ph + 20);
        if (type != 1) continue;
        read_at(fd, (void *)(size_t)vaddr, filesz, off);
        logf("[harness] loaded PT_LOAD vaddr=0x%08x filesz=0x%08x memsz=0x%08x (file offset 0x%x)\n",
             vaddr, filesz, memsz, off);
    }
    for (i = 0; shnum > i; i++) {
        u32 type, off, size, link;
        read_at(fd, sh, 40, shoff + i * shentsize);
        type = rd32(sh + 4);
        off = rd32(sh + 16);
        size = rd32(sh + 20);
        link = rd32(sh + 24);
        if (type != 2) continue;
        if (size > sizeof(symbuf)) {
            logf("[harness] symbol table too large\n");
            exit_now(2);
        }
        read_at(fd, symbuf, size, off);
        symcount = size / 16;
        read_at(fd, sh, 40, shoff + link * shentsize);
        off = rd32(sh + 16);
        size = rd32(sh + 20);
        if (size > sizeof(strbuf)) {
            logf("[harness] string table too large\n");
            exit_now(2);
        }
        read_at(fd, strbuf, size, off);
        strbuf[sizeof(strbuf) - 1] = 0;
        logf("[harness] symbol table: %d entries\n", (int)symcount);
    }
    sys_call(SYS_close, fd, 0, 0, 0, 0, 0);
}

struct pool_patch { u32 addr; void *fn; const char *name; };

/* Every function pointer in TaskUpdata's literal pool that is not vendor libc code. */
static const struct pool_patch core_patches[] = {
    { 0x20193df0u, (void *)stub_msgQCreate, "msgQCreate" },
    { 0x20193df8u, (void *)stub_printf, "printf" },
    { 0x20193e00u, (void *)stub_semBCreate, "semBCreate" },
    { 0x20193e0cu, (void *)stub_socket, "socket" },
    { 0x20193e14u, (void *)stub_bind, "bind" },
    { 0x20193e18u, (void *)stub_listen, "listen" },
    { 0x20193e1cu, (void *)stub_symFindByName, "symFindByName" },
    { 0x20193e34u, (void *)stub_accept, "accept" },
    { 0x20193e38u, (void *)stub_perror, "perror" },
    { 0x20193e40u, (void *)stub_OSSecGet, "OSSecGet" },
    { 0x20193e5cu, (void *)stub_taskDelay, "taskDelay" },
    { 0x20193e60u, (void *)stub_recv, "recv" },
    { 0x20193e80u, (void *)stub_send, "send" },
    { 0x20193e94u, (void *)stub_close, "close" },
    { 0x20193eb0u, (void *)stub_semTake, "semTake" },
    { 0x20193eb4u, (void *)stub_msgQSend, "msgQSend" },
    { 0x20193ec4u, (void *)stub_msgQReceive, "msgQReceive" },
    { 0x20193ed0u, (void *)stub_s29glSectorErase, "s29glSectorErase" },
    { 0x20193ee8u, (void *)stub_s29glWrite, "s29glWrite" },
    { 0x20193efcu, (void *)stub_Reboot, "Reboot" }
};

#define N_CORE ((int)(sizeof(core_patches) / sizeof(core_patches[0])))

static int apply_patch(const struct pool_patch *p)
{
    u32 expect = 0;
    u32 cur = *(volatile u32 *)(size_t)p->addr;
    if (sym_lookup(p->name, &expect) != 0 || expect != cur) {
        logf("[harness] literal pool 0x%08x holds 0x%08x, not %s (0x%08x) - abort\n",
             p->addr, cur, p->name, expect);
        exit_now(9);
    }
    *(volatile u32 *)(size_t)p->addr = (u32)(size_t)p->fn;
    return 1;
}

static int atoi(const char *s)
{
    int v = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (*s - '0'); s++; }
    return v;
}

int harness_main(u32 *sp)
{
    int argc = (int)sp[0];
    char **argv = (char **)(sp + 1);
    const char *fw = "vxWorks";
    int i, n = 0;
    if (argc > 1) fw = argv[1];
    if (argc > 2) max_conn = atoi(argv[2]);
    if (argc > 3) dump_path = argv[3];
    logf("[harness] B04-19 emulation: vendor VxWorks 5.5.1 ARM code (TaskUpdata) under qemu-arm user mode\n");
    load_image(fw);
    for (i = 0; N_CORE > i; i++) n += apply_patch(&core_patches[i]);
    logf("[harness] literal pool 0x20193df0-0x20193efc: %d callee pointer(s) redirected to the shim (", n);
    for (i = 0; N_CORE > i; i++) logf("%s%s", i ? " " : "", core_patches[i].name);
    logf(")\n");
    logf("[harness] TaskUpdata code 0x20193258-0x20193df0 and the vendor bzero/sprintf/sscanf/strlen/strcpy run unmodified\n");
    if (sys_call(SYS_mmap2, FLASH_BASE, FLASH_SIZE, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_FIXED | MAP_ANONYMOUS, -1, 0) != (slong)FLASH_BASE) {
        logf("[harness] cannot map the emulated NOR flash\n");
        exit_now(2);
    }
    memset((void *)(size_t)FLASH_BASE, 0xff, FLASH_SIZE);
    logf("[harness] emulated S29GL NOR flash at 0x%08x (0x%x bytes, erased state 0xFF)\n", FLASH_BASE, FLASH_SIZE);
    logf("[harness] calling vendor TaskUpdata() at 0x%08x\n", TASK_UPDATA);
    ((void (*)(void))(size_t)TASK_UPDATA)();
    logf("[harness] TaskUpdata returned\n");
    return 0;
}

__asm__(".text\n"
        ".globl _start\n"
        "_start:\n"
        "    mov r0, sp\n"
        "    bic sp, sp, #7\n"
        "    bl harness_main\n"
        "    mov r7, #1\n"
        "    mov r0, #0\n"
        "    svc #0");
