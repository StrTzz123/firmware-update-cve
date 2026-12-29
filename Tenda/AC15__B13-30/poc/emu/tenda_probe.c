/* tenda_probe.c - B13-30 research probe (authorized lab emulation only).
 * Sends a Tenda "TENDA_UPGRADE" link-local discovery frame (custom EtherType) on a given
 * interface and listens for replies. Freestanding ARM EABI, raw syscalls, no libc.
 * usage: tenda_probe <ifname> [Q|br] [type]   (Q = EtherType 0x5151, br = 0x7262)
 *        tenda_probe bindtest                 (replicates tendaupload's bind() and dumps /proc/net/packet) */
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

static long sys6(long n, long a, long b, long c, long d, long e, long f) {
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    register long r4 __asm__("r4") = e;
    register long r5 __asm__("r5") = f;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r4), "r"(r5), "r"(r7) : "memory");
    return r0;
}
#define SYS_execve 11
#define SYS_write 4
#define SYS_ioctl 54
#define SYS_poll 168
#define SYS_exit_group 248
#define SYS_socket 281
#define SYS_bind 282
#define SYS_sendto 290
#define SYS_recvfrom 291
#define AF_PACKET 17
#define SOCK_RAW 3
#define SOCK_PACKET 10
#define SIOCGIFINDEX 0x8933

struct sll { u16 family; u16 protocol; int ifindex; u16 hatype; u8 pkttype; u8 halen; u8 addr[8]; };
struct pollfd { int fd; short events; short revents; };

void *memset(void *p, int c, unsigned long n) { u8 *q = p; while (n--) *q++ = (u8)c; return p; }
void *memcpy(void *d, const void *s, unsigned long n) { u8 *a = d; const u8 *b = s; while (n--) *a++ = *b++; return d; }

static int slen(const char *s) { int n = 0; while (s[n]) n++; return n; }
static void outs(const char *s) { sys6(SYS_write, 1, (long)s, slen(s), 0, 0, 0); }
static void outhex(u32 v, int digits) {
    char b[9]; int i;
    for (i = digits - 1; i >= 0; i--) { b[i] = "0123456789abcdef"[v & 15]; v >>= 4; }
    b[digits] = 0; outs(b);
}
static void outdec(long v) {
    char b[16]; int i = 0; int neg = 0;
    if (v < 0) { neg = 1; v = -v; }
    if (!v) b[i++] = '0';
    while (v) { b[i++] = '0' + (v % 10); v /= 10; }
    if (neg) b[i++] = '-';
    b[i] = 0;
    while (i > 0) { char t = b[0]; int j; for (j = 1; j <= i; j++) b[j - 1] = b[j]; b[i - 1] = t; i--; }
    outs(b);
}
static void outerr(const char *what, long rc) { outs(what); outdec(rc); outs(rc < 0 ? " (errno)\n" : "\n"); }

static void dump(const u8 *b, int n) {
    int i, m = n < 64 ? n : 64;
    outs("  len="); outdec(n); outs(" hex:");
    for (i = 0; i < m; i++) { if (!(i & 15)) outs("\n   "); outs(" "); outhex(b[i], 2); }
    outs("\n  ascii@14: ");
    for (i = 14; i < m; i++) { char c[2]; c[0] = (b[i] >= 0x20 && b[i] < 0x7f) ? (char)b[i] : '.'; c[1] = 0; outs(c); }
    outs("\n");
}

static u8 frame[1116];
static u8 rx[2048];

static void bindtest(void) {
    long fd, rc; int i;
    u8 sa[20];
    char *av[3]; char *ev[1];
    fd = sys6(SYS_socket, AF_PACKET, SOCK_PACKET, (long)((0x5151 >> 8) | ((0x5151 & 0xff) << 8)), 0, 0, 0);
    outerr("[bindtest] socket(AF_PACKET, SOCK_PACKET=10, htons(0x5151)) = ", fd);
    memset(sa, 0, sizeof sa);
    sa[0] = 17; sa[1] = 0;                       /* sll_family = AF_PACKET */
    memcpy(sa + 2, "br0", 4);                    /* exactly what tendaupload does: memcpy(&sll.sll_protocol, "br0", 4) */
    outs("[bindtest] sockaddr_ll bytes:");
    for (i = 0; i < 18; i++) { outs(" "); outhex(sa[i], 2); }
    outs("\n");
    rc = sys6(SYS_bind, fd, (long)sa, 16, 0, 0, 0);
    outerr("[bindtest] bind(fd, &sa, 16) = ", rc);
    av[0] = "cat"; av[1] = "/proc/net/packet"; av[2] = 0; ev[0] = 0;
    sys6(SYS_execve, (long)"/bin/cat", (long)av, (long)ev, 0, 0, 0);
    outs("[bindtest] execve cat failed\n");
}

__attribute__((noreturn)) void probe_main(u32 *sp) {
    int argc = (int)sp[0]; char **argv = (char **)&sp[1];
    const char *ifname; u32 ethtype = 0x5151; u16 cmdtype = 1; int ifindex; long fd, cap, rc; int i;
    struct { char name[16]; int idx; } ifr;
    struct sll sa;
    struct pollfd pfd;

    outs("[probe] argc="); outdec(argc);
    for (i = 0; i < argc; i++) { outs(" argv["); outdec(i); outs("]="); outs(argv[i]); }
    outs("\n");
    if (argc > 1 && argv[1][0] == 'b' && argv[1][1] == 'i') { bindtest(); sys6(SYS_exit_group, 0, 0, 0, 0, 0, 0); }
    ifname = argc > 1 ? argv[1] : "lo";
    if (argc > 2) ethtype = (argv[2][0] == 'Q') ? 0x5151 : 0x7262;
    if (argc > 3) cmdtype = (u16)(argv[3][0] - '0');

    outs("[probe] if="); outs(ifname); outs(" ethertype=0x"); outhex(ethtype, 4);
    outs(" type="); outdec(cmdtype); outs("\n");

    rc = sys6(SYS_socket, AF_PACKET, SOCK_PACKET, (long)((ethtype >> 8) | ((ethtype & 0xff) << 8)), 0, 0, 0);
    outerr("[probe] socket(AF_PACKET, SOCK_PACKET=10, htons(ethertype)) = ", rc);
    rc = sys6(SYS_socket, AF_PACKET, SOCK_RAW, (long)((ethtype >> 8) | ((ethtype & 0xff) << 8)), 0, 0, 0);
    outerr("[probe] socket(AF_PACKET, SOCK_RAW=3, htons(ethertype)) = ", rc);
    fd = rc;
    if (fd < 0) sys6(SYS_exit_group, 1, 0, 0, 0, 0, 0);

    memset(&ifr, 0, sizeof ifr);
    for (i = 0; i < 15 && ifname[i]; i++) ifr.name[i] = ifname[i];
    rc = sys6(SYS_ioctl, fd, SIOCGIFINDEX, (long)&ifr, 0, 0, 0);
    if (rc < 0) { outerr("[probe] SIOCGIFINDEX failed ", rc); sys6(SYS_exit_group, 2, 0, 0, 0, 0, 0); }
    ifindex = ifr.idx;
    outs("[probe] ifindex="); outdec(ifindex); outs("\n");

    cap = sys6(SYS_socket, AF_PACKET, SOCK_RAW, 3 /* htons(ETH_P_ALL) */, 0, 0, 0);
    memset(&sa, 0, sizeof sa);
    sa.family = AF_PACKET; sa.protocol = 3; sa.ifindex = ifindex;
    rc = sys6(SYS_bind, cap, (long)&sa, sizeof sa, 0, 0, 0);
    outerr("[probe] bind(capture, ETH_P_ALL) = ", rc);

    memset(frame, 0, sizeof frame);
    for (i = 0; i < 6; i++) frame[i] = 0xff;                       /* dst: broadcast */
    { u8 src[6] = {0x02, 0x11, 0x22, 0x33, 0x44, 0x55}; memcpy(frame + 6, src, 6); }
    frame[12] = (u8)(ethtype >> 8); frame[13] = (u8)(ethtype & 0xff);
    memcpy(frame + 14, "TENDA_UPGRADE", 14);                       /* magic + NUL */
    frame[46] = 0; frame[47] = 0;                                  /* port */
    frame[48] = (u8)(cmdtype >> 8); frame[49] = (u8)(cmdtype & 0xff);
    frame[52] = 0; frame[53] = 1;                                  /* flag */

    memset(&sa, 0, sizeof sa);
    sa.family = AF_PACKET; sa.protocol = (u16)((ethtype >> 8) | ((ethtype & 0xff) << 8));
    sa.ifindex = ifindex; sa.halen = 6;
    for (i = 0; i < 6; i++) sa.addr[i] = 0xff;
    rc = sys6(SYS_sendto, fd, (long)frame, 1116, 0, (long)&sa, sizeof sa);
    outerr("[probe] sendto(1116-byte broadcast frame) = ", rc);

    for (i = 0; i < 30; i++) {
        pfd.fd = (int)cap; pfd.events = 1; pfd.revents = 0;
        rc = sys6(SYS_poll, (long)&pfd, 1, 100, 0, 0, 0);
        if (rc > 0 && (pfd.revents & 1)) {
            long n = sys6(SYS_recvfrom, cap, (long)rx, sizeof rx, 0, 0, 0);
            if (n > 0 && !(rx[0] == 0xff && rx[1] == 0xff && rx[2] == 0xff && rx[3] == 0xff && rx[4] == 0xff && rx[5] == 0xff && rx[12] == frame[12] && rx[13] == frame[13] && n == 1116)) {
                outs("[probe] RX frame:\n"); dump(rx, (int)n);
            } else if (n > 0) {
                outs("[probe] (own TX frame echoed, len="); outdec(n); outs(")\n");
            }
        }
    }
    outs("[probe] done (3 s listen window)\n");
    sys6(SYS_exit_group, 0, 0, 0, 0, 0, 0);
}

__attribute__((naked)) void _start(void) {
    __asm__ volatile("mov r0, sp\n\tbl probe_main\n\tb .");
}
