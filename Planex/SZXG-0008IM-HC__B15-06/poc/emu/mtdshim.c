/* B15-06 PoC test shim, LD_PRELOADed inside the QEMU guest only (the vendor binaries stay untouched).
 * 1. The Malta board has no Realtek flash driver, so /dev/mtdchar* are replaced by regular files
 *    ("flash stand-ins"); ioctl(MEMGETINFO/MEMERASE) is answered so that the vendor writer
 *    sal_sys_fwImage_write() erases+writes into that file and the bytes can be compared afterwards.
 * 2. system() is logged to the console, so the exact commands the vendor code runs are visible.
 * 3. reboot() is refused so that several upgrade cases can be run in one boot.
 * build: clang --target=mips-linux-gnu -march=mips32r2 -mabi=32 -EB -shared -fPIC -nostdlib -fuse-ld=lld */
typedef unsigned int u32;
struct mtd_info_user { unsigned char type; u32 flags; u32 size, erasesize, writesize, oobsize, pad; } __attribute__((packed));
struct erase_info_user { u32 start, length; };

extern char **environ;
extern int fork(void), execve(const char *, char *const[], char *const[]), waitpid(int, int *, int);
extern void _exit(int);
extern int open(const char *, int), read(int, void *, unsigned int), close(int);
extern char *getenv(const char *);

static void say(const char *s) {                                /* raw write(2, s) syscall: no stdio */
    unsigned int n = 0; while (s[n]) n++;
    register long v0 asm("$2") = 4004; register long a0 asm("$4") = 2;
    register long a1 asm("$5") = (long)s; register long a2 asm("$6") = n; register long a3 asm("$7");
    asm volatile("syscall" : "+r"(v0), "=r"(a3) : "r"(a0), "r"(a1), "r"(a2)
                 : "memory", "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25", "hi", "lo");
}

__attribute__((constructor)) static void banner(void) { say("[mtdshim] loaded into the process\n"); }

int ioctl(int fd, unsigned long request, void *arg) {
    if (request == 0x40204d01 && arg) {                         /* MEMGETINFO: one 16 MiB SLC-NAND-like partition */
        struct mtd_info_user *m = arg;
        m->type = 0xf /* MTD_RAM */; m->flags = 0; m->size = 16u << 20; m->erasesize = 64u << 10;
        m->writesize = 1; m->oobsize = 0; m->pad = 0;
        say("[mtdshim] ioctl(MEMGETINFO) on stand-in partition: size=0x1000000 erasesize=0x10000\n");
        return 0;
    }
    if (request == 0x80084d02 && arg) {                         /* MEMERASE: nothing to erase on a RAM file */
        struct erase_info_user *e = arg; u32 i;
        char msg[] = "[mtdshim] ioctl(MEMERASE) start=0x000000 length=0x10000\n";
        if (e->start != 0 && (e->start & 0xfffff))       /* log the first block and then every 16th */
            return 0;
        for (i = 0; i < 8; i++) msg[31 + i] = "0123456789abcdef"[(e->start >> (28 - 4 * i)) & 15];
        for (i = 0; i < 4; i++) msg[48 + i] = "0123456789abcdef"[(e->length >> (12 - 4 * i)) & 15];
        say(msg);
        return 0;
    }
    if (request == 0x40084d02 || request == 0x40084d03)         /* MEMUNLOCK / MEMLOCK */
        return 0;
    say("[mtdshim] ioctl passed through to the kernel\n");
    register long v0 asm("$2") = 4054; register long a0 asm("$4") = fd;
    register long a1 asm("$5") = (long)request; register long a2 asm("$6") = (long)arg; register long a3 asm("$7");
    asm volatile("syscall" : "+r"(v0), "=r"(a3) : "r"(a0), "r"(a1), "r"(a2)
                 : "memory", "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25", "hi", "lo");
    return a3 ? -1 : (int)v0;
}

int system(const char *cmd) {
    int st = 0, pid; char *argv[] = {"/bin/sh", "-c", (char *)cmd, 0};
    say("[mtdshim] system(\""); say(cmd ? cmd : "NULL"); say("\")\n");
    if (!cmd) return 1;
    pid = fork();
    if (pid == 0) {
        char *q = getenv("B15_QEMU");         /* qemu-user cannot exec guest binaries directly: */
        if (q) {                              /* B15_QEMU=<qemu-mips> re-execs the interpreter (user-mode runs only) */
            char *qv[] = {q, "/bin/sh", "-c", (char *)cmd, 0};
            execve(q, qv, environ);
        }
        execve("/bin/sh", argv, environ);    /* full-system run: plain exec, as the vendor libc would do */
        _exit(127);
    }
    if (pid < 0) return -1;
    waitpid(pid, &st, 0);
    return st;
}

int reboot(int cmd) {
    say("[mtdshim] reboot() called by the vendor updater - refused by the test shim\n");
    return -1;
}
