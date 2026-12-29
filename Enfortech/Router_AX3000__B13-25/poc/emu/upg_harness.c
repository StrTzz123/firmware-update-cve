/* Minimal ARM/musl driver for the vendor updater library (libhi_upgrade.so).
 * It calls, in-process, the same service-side entry points that the vendor
 * daemon (hi_appm) runs when it receives an IPC request:
 *   cmd       : hi_hi_upgrade_cmd_ipc(file, 128)          <- CLI "hi_upgrade_cmd file=<image>"
 *   writefile : hi_hi_upgrade_image_write_file_ipc(&req)   <- web upload / TR-069 path
 * The IPC transport itself (hi_ipc_call) is dispatched in-process by ovl_shim.so. */
__asm__(
".syntax unified\n"
".arm\n"
".text\n"
".globl _start\n"
".type _start,%function\n"
"_start:\n"
"  mov r0, sp\n"
"  ldr r1, [sp]\n"
"  add r2, sp, #4\n"
"  mov r3, #0\n"
"  mov r12, #0\n"
"  push {r12}\n"
"  push {r12}\n"
"  push {r0}\n"
"  push {r12}\n"
"  ldr r0, =main\n"
"  bl __libc_start_main\n"
"  .ltorg\n"
);
typedef unsigned int u32;
extern int printf(const char *, ...);
extern void *dlopen(const char *, int);
extern void *dlsym(void *, const char *);
extern char *dlerror(void);
extern unsigned int sleep(unsigned int);
extern int atoi(const char *);
extern int fflush(void *);
extern char *getenv(const char *);
extern void *memset(void *, int, unsigned int);
extern char *strncpy(char *, const char *, unsigned int);
#define RTLD_DEFAULT ((void *)0)
struct req { u32 flag; char filename[128]; u32 len; u32 base; };
static void enable_threads(void)
{
    void (*f)(void) = (void (*)(void))dlsym(RTLD_DEFAULT, "emu_enable_threads");
    if (f) f();
}
int main(int argc, char **argv)
{
    void *h;
    int rc;
    const char *mode = argc > 2 ? argv[2] : "cmd";
    if (argc < 2) { printf("[harness] usage: %s <image> [cmd|writefile]\n", argv[0]); return 2; }
    enable_threads();               /* library constructors must not start the IPC daemon thread */
    h = dlopen("libhi_upgrade.so", 0x102);
    if (!h) { printf("[harness] dlopen failed: %s\n", dlerror()); return 3; }
    enable_threads();
    {
        int (*init)(void) = (int (*)(void))dlsym(h, "hi_upgrade_init");
        if (init) { int irc = init(); printf("[harness] hi_upgrade_init() = 0x%x\n", (u32)irc); fflush(0); }
    }
    if (mode[0] == 'w') {
        int (*fn)(void *) = (int (*)(void *))dlsym(h, "hi_hi_upgrade_image_write_file_ipc");
        struct req r;
        if (!fn) { printf("[harness] dlsym failed: %s\n", dlerror()); return 4; }
        memset(&r, 0, sizeof(r));
        strncpy(r.filename, argv[1], 127);
        printf("[harness] >>> hi_hi_upgrade_image_write_file_ipc(file=%s)\n", r.filename);
        fflush(0);
        rc = fn(&r);
    } else {
        int (*fn)(const char *, int) = (int (*)(const char *, int))dlsym(h, "hi_hi_upgrade_cmd_ipc");
        if (!fn) { printf("[harness] dlsym failed: %s\n", dlerror()); return 4; }
        printf("[harness] >>> hi_hi_upgrade_cmd_ipc(file=%s)\n", argv[1]);
        fflush(0);
        rc = fn(argv[1], 128);
    }
    printf("[harness] <<< return code = 0x%08x (%d)\n", (u32)rc, rc);
    fflush(0);
    {   /* wait until the vendor writer thread has written both slots, or 150 s */
        int (*cnt)(int) = (int (*)(int))dlsym(RTLD_DEFAULT, "emu_mtd_write_count");
        int i;
        const char *w = getenv("EMUV_WAIT");
        int wait_s = w ? atoi(w) : 20;
        for (i = 0; cnt && i < wait_s; i++) sleep(1);
        printf("[harness] mtd data writes: kernela=%d rootfsa=%d\n", cnt ? cnt(10) : -1, cnt ? cnt(12) : -1);
        fflush(0);
        sleep(1);
    }
    printf("[harness] done\n");
    fflush(0);
    return 0;
}
