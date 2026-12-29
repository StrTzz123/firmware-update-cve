/* Freestanding LD_PRELOAD shim (ARM EABI, no libc).
 * Its constructor runs after ld.so/libc init but before server's main(), then exits, so the
 * real server main loop never starts.  It reproduces the one piece of process state that
 * Writefirmdotsh() reads and that main() initialises at server+0x2a2574
 * (*(unsigned short *)0x4766ce = 1), and then calls the vendor function
 * Writefirmdotsh(0) at server ELF virtual address 0x326ee0.
 * Used only inside the QEMU guest. */
__attribute__((constructor)) static void go(void)
{
    void (*wfd)(int) = (void (*)(int))0x326ee0;
    volatile unsigned short *flag = (volatile unsigned short *)0x4766ce;
    register int r7 __asm__("r7") = 248;   /* __NR_exit_group */
    register int r0 __asm__("r0") = 0;
    *flag = 1;
    wfd(0);
    __asm__ volatile("svc 0" : : "r"(r7), "r"(r0) : "memory");
    for (;;) { }
}
