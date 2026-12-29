/* Freestanding ARM LD_PRELOAD shim for the Htek UC926S voip binary (no libc, raw EABI syscalls).
   Loaded only into processes whose /proc/self/comm is "voip". It forks a ptrace-based mini tracer that
   seizes the process (all threads, via PTRACE_O_TRACECLONE) and, for every thread that receives
   SIGSEGV/SIGBUS/SIGILL/SIGABRT/SIGFPE, prints the registers and the last syscalls. A thread that
   jumped to a NULL function pointer (pc == 0, the vendor code calling a missing hardware object's
   method) is parked on a private stack inside an endless nanosleep() instead of killing the process,
   so that the rest of the vendor initialisation can continue in the emulated machine. */
static inline long sys3(long n, long a, long b, long c) {
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r7) : "memory");
    return r0;
}
static inline long sys4(long n, long a, long b, long c, long d) {
    register long r7 __asm__("r7") = n;
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    register long r3 __asm__("r3") = d;
    __asm__ volatile("svc 0" : "+r"(r0) : "r"(r1), "r"(r2), "r"(r3), "r"(r7) : "memory");
    return r0;
}
static char buf[512];
static char comm[32];
static char park_stack[65536] __attribute__((aligned(16)));
static unsigned long ring[16][8];
static int ring_n;
static int ev_n;
static char *put_str(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static char *put_hex(char *p, unsigned long v) {
    int i; *p++ = '0'; *p++ = 'x';
    for (i = 7; i >= 0; i--) { unsigned d = (v >> (i * 4)) & 0xf; *p++ = d < 10 ? (char)('0' + d) : (char)('a' + d - 10); }
    return p;
}
static char *put_dec(char *p, unsigned long v) {
    char t[12]; int n = 0;
    if (!v) { *p++ = '0'; return p; }
    while (v) { t[n++] = (char)('0' + v % 10); v /= 10; }
    while (n) *p++ = t[--n];
    return p;
}
static void emit(char *p) { sys3(4, 2, (long)buf, p - buf); }
static void park(void) {
    long ts[2];
    ts[0] = 1; ts[1] = 0;
    for (;;) sys3(162, (long)ts, 0, 0);      /* nanosleep(1s) forever */
}
static void dump_crash(long tid, int sig) {
    unsigned long regs[18]; long info[4]; char *p; int i, j, n;
    sys4(26, 12, tid, 0, (long)regs);          /* PTRACE_GETREGS */
    sys4(26, 0x4202, tid, 0, (long)info);      /* PTRACE_GETSIGINFO */
    p = buf;
    p = put_str(p, "CRASH tid="); p = put_dec(p, (unsigned long)tid);
    p = put_str(p, " sig="); p = put_dec(p, (unsigned long)sig);
    p = put_str(p, " code="); p = put_hex(p, (unsigned long)info[2]);
    p = put_str(p, " addr="); p = put_hex(p, (unsigned long)info[3]);
    p = put_str(p, " pc="); p = put_hex(p, regs[15]);
    p = put_str(p, " lr="); p = put_hex(p, regs[14]);
    p = put_str(p, " sp="); p = put_hex(p, regs[13]);
    *p++ = '\n'; emit(p);
    p = buf;
    for (i = 0; i <= 5; i++) { p = put_str(p, " r"); p = put_dec(p, (unsigned long)i); p = put_str(p, "="); p = put_hex(p, regs[i]); }
    *p++ = '\n'; emit(p);
    p = buf;
    for (i = 6; i <= 12; i++) { p = put_str(p, " r"); p = put_dec(p, (unsigned long)i); p = put_str(p, "="); p = put_hex(p, regs[i]); }
    *p++ = '\n'; emit(p);
    n = ring_n < 16 ? ring_n : 16;
    for (j = 0; j < n; j++) {
        int k = (ring_n - n + j) & 15;
        p = buf;
        p = put_str(p, "SYS tid="); p = put_dec(p, ring[k][0]);
        p = put_str(p, " nr="); p = put_dec(p, ring[k][1]);
        p = put_str(p, " a0="); p = put_hex(p, ring[k][2]);
        p = put_str(p, " a1="); p = put_hex(p, ring[k][3]);
        p = put_str(p, " a2="); p = put_hex(p, ring[k][4]);
        p = put_str(p, " pc="); p = put_hex(p, ring[k][7]);
        *p++ = '\n'; emit(p);
    }
}
static void tracer(void) {
    long pid = sys3(64, 0, 0, 0);                 /* getppid */
    char *p = buf; long r; int opts = 0;
    r = sys4(26, 0x4206, pid, 0, 0);              /* PTRACE_SEIZE */
    p = put_str(p, "tracer: seize pid="); p = put_dec(p, (unsigned long)pid);
    p = put_str(p, " ret="); p = put_dec(p, (unsigned long)(-r)); *p++ = '\n'; emit(p);
    sys4(26, 0x4207, pid, 0, 0);                  /* PTRACE_INTERRUPT -> PTRACE_EVENT_STOP */
    for (;;) {
        long st = 0; long tid; int stopped, sig, event; long deliver;
        unsigned long regs[18];
        tid = sys4(114, -1, (long)&st, 0x40000000, 0);   /* wait4(-1, &st, __WALL, 0) */
        if (tid < 0) {
            p = buf; p = put_str(p, "tracer: wait4 errno="); p = put_dec(p, (unsigned long)(-tid)); *p++ = '\n'; emit(p);
            sys3(1, 0, 0, 0);
        }
        stopped = ((st & 0xff) == 0x7f);
        if (ev_n < 12) {
            p = buf; p = put_str(p, "EV tid="); p = put_dec(p, (unsigned long)tid);
            p = put_str(p, " st="); p = put_hex(p, (unsigned long)st); *p++ = '\n'; emit(p);
            ev_n++;
        }
        if (!stopped) {
            if (tid == pid) {
                p = buf; p = put_str(p, "tracer: main thread gone status="); p = put_hex(p, (unsigned long)st); *p++ = '\n'; emit(p);
                sys3(1, 0, 0, 0);
            }
            continue;
        }
        sig = (int)((st >> 8) & 0xff);
        event = (int)((st >> 16) & 0xffff);
        deliver = sig;
        if (event == 128 && !opts) {              /* PTRACE_EVENT_STOP: first stop of the main thread */
            r = sys4(26, 0x4200, pid, 0, 0x1 | 0x8 | 0x10);   /* TRACESYSGOOD | TRACECLONE | TRACEEXEC */
            p = buf; p = put_str(p, "tracer: setoptions ret="); p = put_dec(p, (unsigned long)(-r)); *p++ = '\n'; emit(p);
            opts = 1;
            deliver = 0;
        } else if (sig == 0x85) {                 /* syscall-stop (SIGTRAP | 0x80) */
            if (sys4(26, 12, tid, 0, (long)regs) == 0) {
                int k = ring_n & 15;
                ring[k][0] = (unsigned long)tid; ring[k][1] = regs[7]; ring[k][2] = regs[0];
                ring[k][3] = regs[1]; ring[k][4] = regs[2]; ring[k][5] = regs[3]; ring[k][6] = regs[13]; ring[k][7] = regs[15];
                ring_n++;
            }
            deliver = 0;
        } else if (sig == 11 || sig == 7 || sig == 4 || sig == 6 || sig == 8) {
            dump_crash(tid, sig);
            if (regs[15] == 0) {                  /* NULL function pointer call -> park this thread */
                regs[13] = (unsigned long)(park_stack + sizeof(park_stack) - 16);
                regs[14] = (unsigned long)park;
                regs[15] = (unsigned long)park;
                sys4(26, 13, tid, 0, (long)regs); /* PTRACE_SETREGS */
                p = buf; p = put_str(p, "PARKED tid="); p = put_dec(p, (unsigned long)tid);
                p = put_str(p, " at "); p = put_hex(p, (unsigned long)park); *p++ = '\n'; emit(p);
                sys4(26, 24, tid, 0, 0);          /* PTRACE_SYSCALL, signal suppressed */
                continue;
            }
            sys4(26, 7, tid, 0, sig);              /* PTRACE_CONT, let it die from the signal */
            continue;
        }
        if (event == 3 || event == 4) {           /* PTRACE_EVENT_CLONE / EXEC */
            long msg = 0;
            sys4(26, 0x4201, tid, 0, (long)&msg);
            p = buf; p = put_str(p, "tracer: event "); p = put_dec(p, (unsigned long)event);
            p = put_str(p, " tid="); p = put_dec(p, (unsigned long)tid);
            p = put_str(p, " msg="); p = put_dec(p, (unsigned long)msg); *p++ = '\n'; emit(p);
            deliver = 0;
        }
        if (sig == 5 || sig == 19) deliver = 0;   /* SIGTRAP / SIGSTOP: suppress */
        sys4(26, 24, tid, 0, deliver);            /* PTRACE_SYSCALL */
    }
}
__attribute__((constructor)) static void init(void) {
    long fd, n;
    fd = sys3(5, (long)"/proc/self/comm", 0, 0);    /* open */
    n = fd >= 0 ? sys3(3, fd, (long)comm, 16) : 0;  /* read */
    if (fd >= 0) sys3(6, fd, 0, 0);                 /* close */
    if (n < 4 || comm[0] != 'v' || comm[1] != 'o' || comm[2] != 'i' || comm[3] != 'p') return;
    sys3(4, 2, (long)"segv shim loaded\n", 17);
    if (sys3(2, 0, 0, 0) == 0) {                    /* fork: child becomes the tracer */
        tracer();
        sys3(1, 0, 0, 0);
    }
}
