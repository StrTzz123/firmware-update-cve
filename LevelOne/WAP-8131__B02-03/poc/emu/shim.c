/* Lab shim for the Level-2 fused-secure-boot experiment (B02-03).
 *
 * The vendor usr/bin/dumpimage calls ioctl(fd, MEMGETINFO) on the MTD partition named "kernel"
 * (helper at 0xf2d8) before it walks the extracted sections. The x86 host has no MTD device, so
 * this LD_PRELOAD shim answers that one ioctl with the geometry of a NOR partition. Every other
 * ioctl is passed to the real syscall. /proc/mtd itself is a bind-mounted stand-in file.
 * Build: clang --target=aarch64-linux-gnu -nostdlib -shared -fPIC -fuse-ld=lld -o shim.so shim.c
 */
typedef unsigned long ulong;

static long real_ioctl(long fd, ulong req, void *arg)
{
	register long x8 __asm__("x8") = 29; /* __NR_ioctl */
	register long x0 __asm__("x0") = fd;
	register long x1 __asm__("x1") = (long)req;
	register long x2 __asm__("x2") = (long)arg;
	__asm__ volatile("svc 0" : "+r"(x0) : "r"(x8), "r"(x1), "r"(x2) : "memory", "cc");
	return x0;
}

int ioctl(int fd, ulong req, void *arg)
{
	unsigned *u = (unsigned *)arg;
	int i;
	if (req == 0x80204d01UL && arg) { /* MEMGETINFO */
		for (i = 0; i < 8; i++) u[i] = 0;
		((unsigned char *)arg)[0] = 4; /* MTD_NORFLASH */
		u[2] = 0x00480000;              /* size      */
		u[3] = 0x00020000;              /* erasesize */
		u[4] = 0x00000800;              /* writesize */
		return 0;
	}
	return real_ioctl(fd, req, arg);
}
