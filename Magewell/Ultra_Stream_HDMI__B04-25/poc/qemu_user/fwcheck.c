/*
 * B04-25 - Level 2 (qemu-user) harness: feed a .mwf package to the vendor's own parser.
 *
 * It links against the unmodified firmware libraries extracted from
 * ultra_stream_hdmi_rev_e_1_5_372.mwf (usr/lib/libmw_firmware.so.0.4.161, libmw_base.so, libz,
 * libc) and calls the same two functions, with the same arguments, that sbox calls in
 * c_upgrade_impl::check_firmware_file() (sbox 0x12a598..0x12a6a4):
 *
 *     void *handle = 0;
 *     if (mw_fw_create(&handle, path) != 0) reject;          // MRFS header CRC32 + entry CRC32s
 *     u8 hdr[195] = {0};
 *     if (mw_fw_get_info(handle, hdr) != 0) reject;          // layout.ini [Header] -> info block
 *
 * so the return values printed here are the vendor code's verdict on the file given on the
 * command line.  No libc start files are needed (cross built with clang -nostdlib, own _start).
 *
 * Build (build.sh) and run - the package must be on a filesystem that supports MAP_SHARED mmap
 * (tmpfs / local disk; the network home filesystem returns an error here):
 *   qemu-arm -L <rootfs> fwcheck <file.mwf> [more.mwf ...]
 */
typedef unsigned char u8;

extern int mw_fw_create(void **handle, const char *path);
extern int mw_fw_get_info(void *handle, void *hdr);
extern void mw_fw_destroy(void **handle);
extern int printf(const char *fmt, ...);
extern int fflush(void *stream);
#define PRINT(...) (printf(__VA_ARGS__), fflush(0))   /* unbuffered: output survives a crash */

static void run(char **argv, int i)
{
    u8 hdr[195];
    void *handle = 0;
    int r, k;
    for (k = 0; k < 195; k++) hdr[k] = 0;
    PRINT("== %s\n", argv[i]);
    r = mw_fw_create(&handle, argv[i]);
    PRINT("mw_fw_create(&handle, path) = %d -> %s\n", r,
          r == 0 ? "OK (header CRC32 and all entry CRC32s match)" : "ERROR (container check failed)");
    if (r != 0)
        return;
    r = mw_fw_get_info(handle, hdr);
    PRINT("mw_fw_get_info(handle, hdr) = %d -> %s\n", r, r == 0 ? "OK" : "ERROR");
    if (r != 0) {
        mw_fw_destroy(&handle);
        return;
    }
    /* hdr now holds the 195-byte info block sbox goes on to decode (0x12a100) and compare;
     * its raw bytes are an encoded form, so they are not printed. */
    PRINT("VERDICT: accepted by the vendor parser (only CRC32s were checked, no signature)\n");
    mw_fw_destroy(&handle);
}

/* raw exit syscall: no libc start files, so do not run libc's exit handlers */
static void bye(int code)
{
    __asm__ volatile("mov r0, %0\n mov r7, #1\n svc #0" : : "r"(code) : "r0", "r7", "memory");
    for (;;) ;
}

__attribute__((naked)) void _start(void)
{
    __asm__ volatile("ldr r0, [sp]\n"      /* argc */
                     "add r1, sp, #4\n"    /* argv */
                     "b main2\n");
}

void main2(int argc, char **argv)
{
    int i;
    if (argc < 2) {
        PRINT("usage: fwcheck <file.mwf> [...]\n");
        bye(2);
    }
    for (i = 1; i < argc; i++)
        run(argv, i);
    bye(0);
}
