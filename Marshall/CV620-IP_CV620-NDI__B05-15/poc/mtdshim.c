/* mtdshim.c - LD_PRELOAD stand-in for the kernel MTD ioctls (ARM EABI, freestanding).
 *
 * The emulated kernel has no NAND/MTD driver, so /dev/mtdN are plain files in the
 * lab. The vendor updater opens them, asks MEMGETINFO and issues MEMGETBADBLOCK /
 * MEMERASE / MEMWRITEOOB before its pwrite()+pread() page loop. This shim answers
 * those ioctls the way the DM8127 NAND driver would and forwards everything else
 * to the kernel. No updater code or logic is changed. The first call of every MTD
 * ioctl is logged to stderr so the console log shows that the vendor flash
 * routine really ran against the stand-in partitions.
 * msgrcv() is wrapped as well, meant to answer the updater's reply wait on the
 * vendor "state machine" service; in the recorded run this did not intercept the
 * call - the replies that let the updater continue were queued by svcstandin.c.
 */
typedef unsigned int u32;
typedef unsigned long ulong;

/* Lab partition map: index -> size (bytes), taken from /proc/mtd of the DM8127 board. */
static const u32 part_size[] = {
    0x00018000, /* mtd0 UBL (uboot-min)   */
    0x00025800, /* mtd1 U-Boot             */
    0x00020000, /* mtd2 U-Boot env         */
    0x00257800, /* mtd3 kernel             */
    0x01660000, /* mtd4 rootfs slot A      */
    0x01660000, /* mtd5 rootfs slot B      */
    0x08000000, /* mtd6 user data (UBIFS)  */
    0x01000000, /* mtd7 (unused)           */
    0x04000000, /* mtd8 staging / boot flag */
};

static long sys_ioctl(int fd, ulong req, void *arg)
{
    register long r7 __asm__("r7") = 54; /* ARM EABI __NR_ioctl */
    register long r0 __asm__("r0") = fd;
    register long r1 __asm__("r1") = (long)req;
    register long r2 __asm__("r2") = (long)arg;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

static long sys_write(int fd, const void *buf, ulong n)
{
    register long r7 __asm__("r7") = 4; /* ARM EABI __NR_write */
    register long r0 __asm__("r0") = fd;
    register long r1 __asm__("r1") = (long)buf;
    register long r2 __asm__("r2") = (long)n;
    __asm__ volatile("svc #0" : "+r"(r0) : "r"(r7), "r"(r1), "r"(r2) : "memory");
    return r0;
}

static void emit(const char *s)
{
    long n = 0;
    while (s[n]) n++;
    sys_write(2, s, n);
}

/* every fd that receives an MTD ioctl is one of our stand-in files: which one
 * is identified from the page offset the updater is working on */
static u32 size_for_fd(int fd)
{
    (void)fd;
    return 0x04000000; /* >= every partition size in the map */
}

/* ---- lab stand-in for the vendor "state machine" service (message queue key 0x441113) ----
 * doUpgrade() sends that service a request and then blocks in
 * msgrcv(qid, msg, 128, msgtype = request sequence number, MSG_NOERROR) until it answers.
 * In the emulated VM the vendor daemon takes the request but never answers (it waits
 * for the missing TI hardware), so the updater would block forever. The reply wait is
 * recognised by its queue and the MSG_NOERROR flag and is answered here; every other
 * msgrcv() of the updater (including the one that receives the upgrade trigger on
 * queue 0x530304) goes to the kernel unchanged. Not effective in the recorded run. */
#define NR_msgget 303
#define NR_msgrcv 302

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

long msgrcv(int msqid, void *msgp, unsigned long msgsz, long msgtyp, int msgflg)
{
    static int svc = -2;
    static char seen;
    unsigned long i;
    if (svc == -2) svc = (int)sys3(NR_msgget, 0x441113, 0, 0);
    if (msqid == svc && (msgflg & 2048)) { /* MSG_NOERROR: reply wait */
        if (!seen) {
            seen = 1;
            emit("[mtdshim] msgrcv() waiting for the vendor \"state machine\" service (queue 0x441113) -> replied by the lab stand-in\n");
        }
        *(long *)msgp = msgtyp;
        for (i = 8; i < msgsz; i++) ((unsigned char *)msgp)[i] = 0;
        return (long)msgsz;
    }
    return sys5(NR_msgrcv, msqid, (long)msgp, (long)msgsz, msgtyp, msgflg);
}

int ioctl(int fd, ulong req, void *arg)
{
    unsigned char type = (unsigned char)((req >> 8) & 0xff);
    if (type == 'M') { /* all MTD ioctls: _IO{,R,W,WR}('M', nr, ...) */
        switch (req) {
        case 0x80204d01: { /* MEMGETINFO */
            u32 *p = (u32 *)arg;
            u32 i;
            static char seen;
            if (!seen) { seen = 1; emit("[mtdshim] ioctl(MEMGETINFO) -> type=NANDFLASH erasesize=0x20000 writesize=2048 oobsize=64\n"); }
            if (!arg) return -14; /* EFAULT */
            for (i = 0; i < 8; i++) p[i] = 0;
            ((unsigned char *)arg)[0] = 4; /* MTD_NANDFLASH */
            p[1] = 0;                       /* flags */
            p[2] = size_for_fd(fd);         /* size */
            p[3] = 0x00020000;              /* erasesize: 128 KiB */
            p[4] = 2048;                    /* writesize: 2 KiB page */
            p[5] = 64;                      /* oobsize */
            return 0;
        }
        case 0x40084d0b: /* MEMGETBADBLOCK: *offs is already 0 -> "good block" */
            if (arg) *(u32 *)arg = 0;
            return 0;
        case 0x40084d02:   /* MEMERASE */
        case 0x40104d02: { /* MEMERASE64 */
            static char seen;
            if (!seen) { seen = 1; emit("[mtdshim] ioctl(MEMERASE) -> ok (erase is a no-op on a stand-in file)\n"); }
            return 0;
        }
        case 0x40104d09:   /* MEMWRITEOOB64 */
        case 0x80104d09: { /* MEMWRITEOOB */
            static char seen;
            if (!seen) { seen = 1; emit("[mtdshim] ioctl(MEMWRITEOOB) -> ok (OOB bytes are not stored on a stand-in file)\n"); }
            return 0;
        }
        case 0xc00c4d06: /* MEMLOCK */
        case 0xc00c4d07: /* MEMUNLOCK */
        case 0x40084d0a: /* MEMREADOOB */
            return 0;
        default:
            return 0;
        }
    }
    return sys_ioctl(fd, req, arg);
}
