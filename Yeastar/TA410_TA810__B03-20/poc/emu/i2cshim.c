/* B03-20 emulation stand-in for the DM2016 I2C eeprom (lab hook, not vendor code).
 *
 * The package-supplied updater `firmware_update` reads the hardware identity from an I2C
 * eeprom at slave address 0x50 (i2c_open_bus / dm2016_eeprom_read: open("/dev/i2c-N"),
 * ioctl I2C_TIMEOUT / I2C_RETRIES / I2C_TENBIT, then I2C_RDWR = write one register byte,
 * I2C_RDWR = read N bytes). qemu-user has no I2C bus, so this library - preloaded into the
 * guest processes only - answers exactly those calls with the 128-byte image below; every
 * other open()/ioctl() is passed to the kernel unchanged. The vendor binaries stay untouched.
 *
 * Build (no ARM toolchain needed):  see jail_build.sh (clang -mfloat-abi=soft -nostdlib + lld).
 */
typedef unsigned short __u16;
typedef unsigned char __u8;
typedef unsigned int __u32;

struct i2c_msg {
    __u16 addr;
    __u16 flags; /* bit 0 = I2C_M_RD */
    __u16 len;
    __u8 *buf;
};
struct i2c_rdwr_ioctl_data {
    struct i2c_msg *msgs;
    __u32 nmsgs;
};

extern int *__errno_location(void);

static long sys3(int n, long a, long b, long c)
{
    register long r7 __asm__("r7") = n; /* ARM EABI: syscall number in r7, svc #0 */
    register long r0 __asm__("r0") = a;
    register long r1 __asm__("r1") = b;
    register long r2 __asm__("r2") = c;
    __asm__ volatile("svc 0"
                     : "+r"(r0)
                     : "r"(r7), "r"(r1), "r"(r2)
                     : "memory", "cc");
    return r0;
}

static int fix(long r)
{
    if ((unsigned long)r >= (unsigned long)-4095L) {
        *__errno_location() = (int)-r;
        return -1;
    }
    return (int)r;
}

static int starts(const char *s, const char *p)
{
    while (*p) {
        if (*s++ != *p++)
            return 0;
    }
    return 1;
}

/* what the device eeprom holds for a TA410/TA810 (hardware_info_read parses
 * "YSP<product>H<hwver>M<model>S<rev>N<serial>"); the image is a build-time define */
static const char EEPROM[128] = EEPROM_IMAGE;
static __u8 reg;
static int fakefd = -1;

static int do_open(const char *path, int flags, int mode)
{
    if (starts(path, "/dev/i2c-")) {
        fakefd = (int)sys3(5, (long)"/dev/null", 2L, 0L); /* syscall open */
        return fix(fakefd);
    }
    return fix(sys3(5, (long)path, (long)flags, (long)mode));
}

int open(const char *path, int flags, ...)
{
    __builtin_va_list ap;
    int mode;
    __builtin_va_start(ap, flags);
    mode = __builtin_va_arg(ap, int);
    __builtin_va_end(ap);
    return do_open(path, flags, mode);
}

int open64(const char *path, int flags, ...)
{
    __builtin_va_list ap;
    int mode;
    __builtin_va_start(ap, flags);
    mode = __builtin_va_arg(ap, int);
    __builtin_va_end(ap);
    return do_open(path, flags, mode);
}

int ioctl(int fd, unsigned long req, ...)
{
    __builtin_va_list ap;
    void *arg;
    __builtin_va_start(ap, req);
    arg = __builtin_va_arg(ap, void *);
    __builtin_va_end(ap);
    if (fd == fakefd) {
        unsigned int i;
        struct i2c_rdwr_ioctl_data *d;
        if (req != 0x0707) /* I2C_TIMEOUT / I2C_RETRIES / I2C_TENBIT */
            return 0;
        d = (struct i2c_rdwr_ioctl_data *)arg;
        for (i = 0; i < d->nmsgs; i++) {
            struct i2c_msg *m = &d->msgs[i];
            unsigned int j;
            if (m->flags & 1) { /* read: current register onwards */
                for (j = 0; j < m->len; j++)
                    m->buf[j] = (__u8)EEPROM[(reg + j) & 127];
            } else { /* write: first byte is the register index */
                reg = m->buf[0];
            }
        }
        return (int)d->nmsgs;
    }
    return fix(sys3(54, fd, (long)req, (long)arg));
}
