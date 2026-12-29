/* A minimal runtime adapter for this ARM EABI experiment only.
 * No device, service, login, upgrade or application logic is implemented here.
 * Existing glibc functions supply stdio, libc startup and C locale tables.
 * Other uClibc ABI differences (e.g. FILE layout) are not covered. */
typedef int (*main_fn)(int, char **, char **);
typedef void (*init_fn)(void);
extern int __libc_start_main(main_fn, int, char **, init_fn, init_fn, init_fn, void *);
extern const unsigned short **__ctype_b_loc(void);
extern const int **__ctype_tolower_loc(void), **__ctype_toupper_loc(void);
extern int fgetc_unlocked(void *), fputc_unlocked(int, void *);
extern void *stdout;
const unsigned short *__ctype_b;
const int *__ctype_tolower, *__ctype_toupper;
void *__stdout;
int __fgetc_unlocked(void *f) { return fgetc_unlocked(f); }
int __fputc_unlocked(int c, void *f) { return fputc_unlocked(c, f); }
int __uClibc_main(main_fn main, int argc, char **argv, init_fn init, init_fn fini, init_fn rtld_fini, void *stack_end) {
    __ctype_b = *__ctype_b_loc();
    __ctype_toupper = *__ctype_toupper_loc();
    __ctype_tolower = *__ctype_tolower_loc();
    __stdout = stdout;
    return __libc_start_main(main, argc, argv, init, fini, rtld_fini, stack_end);
}
