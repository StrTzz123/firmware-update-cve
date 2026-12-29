/* Runtime adapter: the firmware is linked against uClibc but ships no libc at all
 * (/lib in the app partition is empty).  The vendor binaries are loaded with Debian's
 * armel glibc instead; this tiny object (installed as libc.so.0, with ld-uClibc.so.0 a
 * symlink to ld-linux.so.3) provides the few uClibc ABI entry points they import.
 * No firmware logic is implemented here.
 * Build: clang --target=arm-linux-gnueabi -march=armv6 -mfloat-abi=soft -Os -fPIC -c compat.c -o compat.o
 *        ld.lld -m armelf_linux_eabi -shared -soname libc.so.0 -o libc.so.0 compat.o libc.so.6 libresolv.so.2
 * (base idea from the earlier emulation_evidence/support/compat.c; adds the uClibc ctype tables
 *  and the stdout/stderr pointer copies that spk carries in its own .bss) */
typedef int (*main_fn)(int, char **, char **);
typedef void (*init_fn)(void);
extern int __libc_start_main(main_fn, int, char **, init_fn, init_fn, init_fn, void *);
extern const unsigned short **__ctype_b_loc(void);
extern const int **__ctype_tolower_loc(void), **__ctype_toupper_loc(void);
extern int fgetc_unlocked(void *), fputc_unlocked(int, void *);
extern void *stdout;
extern void *fdopen(int, const char *);
extern void *dlsym(void *, const char *);
const unsigned short *__ctype_b;
const int *__ctype_tolower, *__ctype_toupper;
void *__stdout;
int __fgetc_unlocked(void *f) { return fgetc_unlocked(f); }
int __fputc_unlocked(int c, void *f) { return fputc_unlocked(c, f); }
int __uClibc_main(main_fn main, int argc, char **argv, init_fn init, init_fn fini, init_fn rtld_fini, void *stack_end) {
    void **p;
    __ctype_b = *__ctype_b_loc();
    __ctype_toupper = *__ctype_toupper_loc();
    __ctype_tolower = *__ctype_tolower_loc();
    __stdout = stdout;
    /* spk defines `stdout`/`stderr` as common symbols in its own .bss and reads them through the GOT;
     * under uClibc those are the libc FILE pointers.  Give them real streams on fd 1 / 2. */
    if ((p = (void **)dlsym((void *)0, "stdout")) && !*p) *p = fdopen(1, "w");
    if ((p = (void **)dlsym((void *)0, "stderr")) && !*p) *p = fdopen(2, "w");
    return __libc_start_main(main, argc, argv, init, fini, rtld_fini, stack_end);
}
