/* Emulation stubs for two libsal calls that depend on switch hardware / the config partition, which do not
 * exist in qemu-user emulation:
 *   sal_sys_macAddr_get  - real code ioctl()s the switch ASIC driver /dev/ski
 *   sal_sys_userInfo_get - real code decrypts the admin password from the config record (/mnt/record, /cfgshm)
 * The stubs only make the MFUU challenge-response deterministic (fixed MAC, password "admin"); they do not
 * touch the vulnerable code path in mfuu_main (auth check, WRQ handling, system()).
 * Freestanding MIPS32 BE o32, raw write(2) syscall for the marker lines. */
static inline long mips_write(int fd, const void *buf, unsigned long n)
{
    register long v0 __asm__("$2") = 4004;          /* __NR_write (o32) */
    register long a0 __asm__("$4") = fd;
    register long a1 __asm__("$5") = (long)buf;
    register long a2 __asm__("$6") = (long)n;
    register long a3 __asm__("$7");
    __asm__ volatile("syscall" : "+r"(v0), "=r"(a3) : "r"(a0), "r"(a1), "r"(a2)
                     : "memory", "$1", "$3", "$8", "$9", "$10", "$11", "$12", "$13", "$14", "$15", "$24", "$25", "hi", "lo");
    return v0;
}
static void msg(const char *s, unsigned long n) { mips_write(2, s, n); }
/* resolved by the guest loader against libc; keeps the host loader of qemu child processes quiet */
extern int unsetenv(const char *name);

int sal_sys_macAddr_get(unsigned char *buf)
{
    static const unsigned char mac[6] = {0x00, 0x11, 0x22, 0x33, 0x44, 0x55};
    int i;
    msg("[shim] sal_sys_macAddr_get\n", 27);
    unsetenv("LD_PRELOAD");
    if (!buf) return 0x205;
    for (i = 0; i < 6; i++) buf[i] = mac[i];
    return 0;
}

int sal_sys_userInfo_get(void *buf)
{
    static const char pw[] = "admin";
    unsigned char *p = (unsigned char *)buf;
    int i;
    msg("[shim] sal_sys_userInfo_get\n", 29);
    unsetenv("LD_PRELOAD");
    if (!p) return -1;
    for (i = 0; i < 0x560; i++) p[i] = 0;
    for (i = 0; i < 6; i++) { p[i] = (unsigned char)pw[i]; p[0x21 + i] = (unsigned char)pw[i]; }
    return 0;
}
