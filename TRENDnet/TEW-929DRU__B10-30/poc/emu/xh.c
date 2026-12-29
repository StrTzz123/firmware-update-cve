/* xh.c - static x86-64 trampoline: runs guest (aarch64) ELFs under qemu-aarch64 without binfmt_misc.
 *
 *   direct : xh <elf> [args...]
 *   shim   : #!/xh /bin/busybox:<argv0>      (file that stands in for a busybox applet or a guest ELF)
 *            kernel runs: xh <elf>:<argv0> <shim-path> [args...]   -> shim path dropped, argv[0] = <argv0>
 *   script : #!/xh /bin/busybox=<argv0>      (file is a guest shell script)
 *            kernel runs: xh <elf>=<argv0> <script-path> [args...] -> script path kept
 *
 * qemu is started as: qemu-aarch64 -L / [-0 <argv0>] <elf> [args...]
 * Build: gcc -static -O2 -o xh xh.c
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    char spec[4096];
    char *elf, *colon, *argv0 = NULL;
    int first, n = argc + 8, k = 0, keep_script = 0;
    char *na[n];

    if (argc < 2) {
        static const char msg[] = "xh: usage: xh <elf>[:<argv0>][=<argv0>] [args...]\n";
        if (write(2, msg, sizeof(msg) - 1) < 0)
            return 126;
        return 126;
    }
    strncpy(spec, argv[1], sizeof(spec) - 1);
    spec[sizeof(spec) - 1] = 0;
    elf = spec;
    colon = strchr(spec, ':');        /* ':' -> shim mode */
    if (!colon) {
        colon = strchr(spec, '=');    /* '=' -> script-interpreter mode */
        keep_script = 1;
    }
    if (colon) {
        *colon = 0;
        argv0 = colon + 1;
    }
    first = (argv0 && !keep_script) ? 3 : 2;
    na[k++] = "qemu-aarch64";
    na[k++] = "-L";
    na[k++] = "/";
    if (argv0) {
        na[k++] = "-0";
        na[k++] = argv0;
    }
    na[k++] = elf;
    for (int i = first; i < argc; i++)
        na[k++] = argv[i];
    na[k] = NULL;
    unsetenv("LD_PRELOAD");
    unsetenv("LD_LIBRARY_PATH");
    execv("/xh.qemu", na);
    perror("xh: execv /xh.qemu");
    return 126;
}
