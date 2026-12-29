/* svcstandin.c - freestanding ARM (EABI) lab stand-in for the vendor "state machine"
 * service the updater talks to (SysV message queue key 0x441113).
 *
 * doUpgrade() of /opt/lumens/upgrade first sends a request to that service
 * (upgrade 0xf920 -> 0x137b0 -> 0x1289c -> 0x121f0) and then blocks in
 * msgrcv(qid, msg, 128, msgtype = msg->mtext[8], MSG_NOERROR) until the service
 * answers. In the emulated VM the vendor service does not answer (it waits for
 * the missing TI hardware), so the updater would block forever. This helper plays
 * the service: it receives requests on that queue and echoes each one back with
 * the message type the updater waits for (requests are consumed by the vendor
 * daemon itself in the VM, so the replies are queued by type number). It also creates the 944-byte shared
 * memory segment (key 0x98019) the updater attaches its progress state to.
 * No vendor code is touched.
 *
 * usage: svcstandin            (runs until killed; logs to stderr)
 */
typedef unsigned int u32;
typedef unsigned long ulong;

#define NR_write 4
#define NR_exit 1
#define NR_msgget 303
#define NR_msgrcv 302
#define NR_msgsnd 301
#define NR_shmget 307   /* ARM EABI: msgsnd 301, msgrcv 302, msgget 303, shmget 307 (checked with qemu-arm -strace) */
#define NR_nanosleep 166

struct msgbuf132 {
    long mtype;
    char mtext[128];
};

static long sys3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

long sys5(long nr, long a, long b, long c, long d, long e);
/* six-argument syscall: C prototype long sys5(long nr, long a, long b, long c, long d, long e) */
__asm__(
    ".text\n"
    ".global sys5\n"
    ".type sys5, %function\n"
    "sys5:\n"
    "    push {r4, r5, r6, lr}\n"
    "    ldr  r4, [sp, #16]\n"
    "    ldr  r5, [sp, #20]\n"
    "    push {r4, r5}\n"
    "    mov  r7, r0\n"
    "    mov  r0, r1\n"
    "    mov  r1, r2\n"
    "    mov  r2, r3\n"
    "    mov  r3, r4\n"
    "    svc  #0\n"
    "    add  sp, sp, #8\n"
    "    pop  {r4, r5, r6, pc}\n");

static char ob[512];
static int oi;

static void ch(char c)
{
    if (oi < (int)sizeof(ob) - 1) ob[oi++] = c;
}

static void st(const char *s)
{
    while (*s) ch(*s++);
}

static void dec(long v)
{
    char b[12];
    int i = 0;
    if (v < 0) {
        ch('-');
        v = -v;
    }
    do {
        b[i++] = (char)('0' + (v % 10));
        v /= 10;
    } while (v);
    while (i--) ch(b[i]);
}

static void hex(u32 v)
{
    int i;
    for (i = 28; i >= 0; i -= 4) {
        u32 d = (v >> i) & 0xf;
        ch((char)(d < 10 ? '0' + d : 'a' + d - 10));
    }
}

static void hex2(unsigned char v)
{
    ch((char)((v >> 4) < 10 ? '0' + (v >> 4) : 'a' + (v >> 4) - 10));
    ch((char)((v & 15) < 10 ? '0' + (v & 15) : 'a' + (v & 15) - 10));
}

static void flush(void)
{
    long n = 0;
    while (n < oi) {
        long w = sys3(NR_write, 2, (long)(ob + n), oi - n);
        if (w <= 0) break;
        n += w;
    }
    oi = 0;
}

static struct timespec {
    long s, ns;
} ts = {0, 200000000};

struct msgbuf132 m, r;
static u32 seen[64];
static int nseen;

void cmain(long *sp)
{
    long qid, n, i;
    u32 tid;
    (void)sp;
    qid = sys3(NR_shmget, 0x98019, 944, 01000 | 0666);
    st("[svc-standin] shmget(0x98019, 944) -> ");
    dec(qid);
    st("\n");
    qid = sys3(NR_msgget, 0x441113, 01000 | 0666, 0);
    st("[svc-standin] msgget(0x441113) -> msqid ");
    dec(qid);
    st("\n");
    flush();
    if (qid < 0) sys3(NR_exit, 1, 0, 0);
    if (sp[0] > 1) {
        /* "svcstandin reply": queue the replies now and exit. The updater drops stale
         * messages when it starts, so this is called a few seconds after its start. */
        for (i = 0; i < 40; i++) {
            tid = (u32)(45 + i);
            r.mtype = (long)tid;
            for (n = 0; n < 128; n++) r.mtext[n] = 0;
            n = sys3(NR_msgsnd, qid, (long)&r, 128);
        }
        st("[svc-standin reply] queued 40 replies of 128 bytes, message types 45..84 (last msgsnd -> ");
        dec(n);
        st(")\n");
        flush();
        sys3(NR_exit, 0, 0, 0);
    }
    for (;;) {
        n = sys5(NR_msgrcv, qid, (long)&m, 128, 0, 0);
        if (n != 128) {
            st("[svc-standin] msgrcv returned ");
            dec(n);
            st("\n");
            flush();
            sys3(NR_nanosleep, (long)&ts, 0, 0);
            continue;
        }
        tid = *(volatile u32 *)(m.mtext + 8);
        st("[svc-standin] request on queue: mtype=");
        dec(m.mtype);
        st(" reply type field (mtext[8])=");
        dec((long)tid);
        st(" mtext[0..47] =");
        for (i = 0; i < 48; i++) {
            st(" ");
            hex2((unsigned char)m.mtext[i]);
        }
        st("\n");
        if (tid == 0 || (long)tid == m.mtype || tid > 0xffff) {
            st("[svc-standin]   not a request (no reply)\n");
            flush();
            continue;
        }
        for (i = 0; i < nseen; i++) {
            if (seen[i] == tid) break;
        }
        if (i < nseen) {
            st("[svc-standin]   request type already answered once (no reply)\n");
            flush();
            continue;
        }
        if (nseen < 64) seen[nseen++] = tid;
        r.mtype = (long)tid;
        for (i = 0; i < 128; i++) r.mtext[i] = m.mtext[i];
        n = sys3(NR_msgsnd, qid, (long)&r, 128);
        st("[svc-standin]   reply sent: msgsnd(qid, mtype=");
        dec((long)tid);
        st(", 128 bytes) -> ");
        dec(n);
        st("\n");
        flush();
    }
}

__asm__(
    ".global _start\n"
    "_start:\n"
    "    mov r0, sp\n"
    "    bl cmain\n"
    "    mov r7, #1\n"
    "    svc #0\n");
