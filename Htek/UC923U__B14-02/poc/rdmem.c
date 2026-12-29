/* rdmem.c -- static freestanding MIPS32r2 o32 helper (no libc).
 * usage: rdmem <pid> <offset-decimal> <len-decimal>
 * prints the bytes read from /proc/<pid>/mem at <offset> as hex, e.g. "0x00000001\n".
 * Raw syscalls only: open(4005) lseek(4019) read(4003) write(4004) exit(4001).
 */
#define NULL ((void *)0)

static long sys3(long n, long a, long b, long c)
{
    register long r2 __asm__("$2") = n;
    register long r4 __asm__("$4") = a;
    register long r5 __asm__("$5") = b;
    register long r6 __asm__("$6") = c;
    register long r7 __asm__("$7");
    __asm__ volatile("syscall"
                     : "+r"(r2), "=r"(r7)
                     : "r"(r4), "r"(r5), "r"(r6)
                     : "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15",
                       "$24", "$25", "hi", "lo", "memory");
    return r7 ? -r2 : r2;
}

static void wr(int fd, const char *s, int n) { sys3(4004, fd, (long)s, n); }
static void put(int fd, const char *s) { int n = 0; while (s[n]) n++; wr(fd, s, n); }
static int hex(char *b, unsigned long v, int bytes)
{
    int i;
    b[0] = '0'; b[1] = 'x';
    for (i = 0; i < bytes * 2; i++) {
        unsigned d = (unsigned)((v >> ((bytes * 2 - 1 - i) * 4)) & 0xf);
        b[2 + i] = (char)(d < 10 ? '0' + d : 'a' + d - 10);
    }
    return 2 + bytes * 2;
}
static void app(char *b, int *k, const char *s)
{
    while (*s) b[(*k)++] = *s++;
}
static unsigned long parse_dec(const char *s)
{
    unsigned long v = 0;
    while (*s >= '0' && *s <= '9') { v = v * 10 + (unsigned long)(*s - '0'); s++; }
    return v;
}

int main(int argc, char **argv)
{
    char path[40];
    unsigned char buf[64];
    const char *p = "/proc/";
    int i = 0, j = 0, fd;
    long n;
    unsigned long pid, off, len, val = 0;
    if (argc < 4) { put(2, "usage: rdmem <pid> <offset> <len>\n"); return 2; }
    pid = parse_dec(argv[1]); off = parse_dec(argv[2]); len = parse_dec(argv[3]);
    if (len == 0 || len > sizeof(buf)) { put(2, "bad len\n"); return 2; }
    while (*p) path[i++] = *p++;
    j = i;
    do { path[i++] = (char)('0' + (pid % 10)); pid /= 10; } while (pid);
    /* reverse the digits */
    { int a = j, b = i - 1; while (a < b) { char t = path[a]; path[a] = path[b]; path[b] = t; a++; b--; } }
    { const char *m = "/mem"; while (*m) path[i++] = *m++; }
    path[i] = 0;
    fd = (int)sys3(4005, (long)path, 0, 0);
    if (fd < 0) { char e[40]; int k = 0; app(e, &k, "open failed errno="); k += hex(e + k, (unsigned long)(-fd), 4); e[k++] = '\n'; wr(2, e, k); return 1; }
    if (sys3(4019, fd, (long)off, 0) < 0) { put(2, "lseek failed\n"); return 1; }
    n = sys3(4003, fd, (long)buf, (long)len);
    if (n != (long)len) { char e[40]; int k = 0; app(e, &k, "read failed errno="); k += hex(e + k, (unsigned long)(-n), 4); e[k++] = '\n'; wr(2, e, k); return 1; }
    for (j = 0; j < (int)len; j++) val = (val << 8) | buf[j];
    {
        char out[96];
        int k = 0;
        app(out, &k, path);
        app(out, &k, " +");
        k += hex(out + k, off, 4);
        app(out, &k, " = ");
        k += hex(out + k, val, (int)len);
        out[k++] = '\n';
        wr(1, out, k);
    }
    return 0;
}

__asm__(".text\n.globl __start\n.type __start,@function\n__start:\n"
        "\tlw $4, 0($sp)\n"
        "\taddiu $5, $sp, 4\n"
        "\taddiu $sp, $sp, -16\n"
        "\tjal main\n"
        "\tnop\n"
        "\tmove $4, $2\n"
        "\tli $2, 4001\n"
        "\tsyscall\n");
