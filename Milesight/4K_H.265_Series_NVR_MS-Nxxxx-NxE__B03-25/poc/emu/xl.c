/* xl.c - static x86-64 launcher for the qemu-user jail of CVE report B03-25 (Milesight NVR).
 *
 * qemu-user 10.2 cannot exec a guest ELF from a guest process (ENOEXEC), so every program the
 * vendor updater starts through system()/popen() needs a hand-off.  In the scratch copy of the
 * rootfs the busybox applet links /bin/sh, /bin/cat, /bin/grep, /bin/chmod are replaced by
 * shim scripts
 *
 *     #!/tmp/xl /bin/busybox:<applet>
 *
 * The host kernel runs this program as the script interpreter; it re-execs the static
 * qemu-aarch64 on the UNMODIFIED vendor busybox with argv[0] overridden to the applet name.
 * The vendor binaries themselves are never patched.  Every hand-off is logged to /tmp/xl.log.
 * build: gcc -static -O2 -o xl xl.c
 */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define QEMU "/tmp/qemu-aarch64"

int main(int argc, char **argv)
{
    int i, n = 0, log;
    char **na, *elf, *argv0 = NULL, *colon;
    if (argc < 3)
        return 126;
    elf = argv[1];
    colon = strrchr(elf, ':');
    if (colon) { *colon = 0; argv0 = colon + 1; }      /* "/bin/busybox:cat" -> elf + argv0 */
    log = open("/tmp/xl.log", O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (log >= 0) {
        dprintf(log, "XL %s", elf);
        if (argv0) dprintf(log, " -0 %s", argv0);
        for (i = 3; i < argc; i++) dprintf(log, " %s", argv[i]);   /* argv[2] = shim path */
        dprintf(log, "\n");
        close(log);
    }
    na = calloc(argc + 6, sizeof(char *));
    na[n++] = "qemu-aarch64"; na[n++] = "-L"; na[n++] = "/";
    if (argv0) { na[n++] = "-0"; na[n++] = argv0; }
    na[n++] = elf;                                   /* qemu options must precede the program */
    for (i = 3; i < argc; i++) na[n++] = argv[i];
    na[n] = NULL;
    execv(QEMU, na);
    perror("xl: execv " QEMU);
    return 126;
}
