/* launch.c - freestanding ARM (EABI) driver for the unmodified vendor updater.
 *
 * It does what lumensCms does on the real device: create the SysV message queue
 * the updater waits on and queue one "upgrade" message, then exec the vendor
 * binary itself (no patching of /opt/lumens/upgrade):
 *
 *   msgget(0x530304, IPC_CREAT|0666)
 *   msgsnd(qid, {mtype=25, mtext[128]}, 128, 0)
 *   execve(argv[5], &argv[5], environ)
 *
 * Offsets are taken from the vendor binary (main, upgrade 0xc338):
 *   msgrcv(qid, buf=0x22738, 128, type 25, 0); status struct r5 = 0x22690
 *   cmd  = [r5+0xb8] = 0x22748 = mtext + 0x0c  (must be 812 = 0x32c)
 *   arg  = [r5+0xbc] = 0x2274c = mtext + 0x10  (path selector: 0x200 = /tmp/fwBin/)
 *   -> doUpgrade(arg) -> verify function 0xb3ec
 *
 * usage: launch <key_hex> <mtype_dec> <cmd_hex> <arg_hex> <program> [args...]
 */
typedef unsigned int u32;
typedef unsigned long ulong;

#define NR_msgget 303   /* ARM EABI numbers: msgsnd 301, msgrcv 302, msgget 303 */
#define NR_msgsnd 301
#define NR_write 4
#define NR_exit 1
#define NR_execve 11

static long sys3(long n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

static void puts_(const char *s)
{
    long n = 0;
    while (s[n]) n++;
    sys3(NR_write, 2, (long)s, n);
}

static ulong hex2ul(const char *s)
{
    ulong v = 0;
    while (*s) {
        char c = *s++;
        if (c >= '0' && c <= '9') v = v * 16 + (c - '0');
        else if (c >= 'a' && c <= 'f') v = v * 16 + (c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') v = v * 16 + (c - 'A' + 10);
    }
    return v;
}

static ulong dec2ul(const char *s)
{
    ulong v = 0;
    while (*s >= '0' && *s <= '9') v = v * 10 + (*s++ - '0');
    return v;
}

struct msgbuf25 {
    long mtype;
    char mtext[128];
};

void cmain(long *sp)
{
    long argc = sp[0];
    char **argv = (char **)&sp[1];
    static struct msgbuf25 m;
    long qid, r, i;
    u32 cmd, arg;

    if (argc < 6) {
        puts_("launch: usage: launch <key_hex> <mtype_dec> <cmd_hex> <arg_hex> <program> [args...]\n");
        sys3(NR_exit, 2, 0, 0);
    }
    for (i = 0; i < 128; i++) m.mtext[i] = 0;
    qid = sys3(NR_msgget, (long)hex2ul(argv[1]), 01000 | 0666, 0);
    if (qid < 0) {
        puts_("launch: msgget failed\n");
        sys3(NR_exit, 1, 0, 0);
    }
    m.mtype = (long)dec2ul(argv[2]);
    cmd = (u32)hex2ul(argv[3]);
    arg = (u32)hex2ul(argv[4]);
    *(volatile u32 *)(m.mtext + 0xc) = cmd;
    *(volatile u32 *)(m.mtext + 0x10) = arg;
    r = sys3(NR_msgsnd, qid, (long)&m, 128);
    if (r < 0) {
        puts_("launch: msgsnd failed\n");
        sys3(NR_exit, 1, 0, 0);
    }
    /* argv[argc] is the terminating NULL, the environment array follows it. */
    r = sys3(NR_execve, (long)argv[5], (long)&argv[5], (long)&argv[argc + 1]);
    puts_("launch: execve failed\n");
    sys3(NR_exit, 127, 0, 0);
}

__asm__(
    ".global _start\n"
    "_start:\n"
    "    mov r0, sp\n"
    "    bl cmain\n"
    "    mov r7, #1\n"
    "    svc #0\n");
