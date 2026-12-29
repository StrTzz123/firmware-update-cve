/* xl.c - static x86-64 launcher used as "#!" interpreter of shim scripts inside the emulated rootfs.
 * Shebang form:  #!/host/xl <guest-ELF>[:argv0]      (a shebang carries ONE argument; the shim's own
 *                path is dropped from argv)
 * Effect:        execv("/host/qemu", {"qemu-aarch64","-L","/",<guest-ELF>[,"-0",argv0]?,args...})
 * So the VENDOR aarch64 binary itself still executes (under qemu-aarch64 user mode); only the exec
 * hand-off that this qemu-user build cannot do by itself (guest execve of a guest ELF -> ENOEXEC) is
 * bridged. Every handed-off command line is appended to /tmp/xl.log (evidence of what abox executed).
 * Safety: 'cat' used for writing a file (stdout is a regular file) is blocked, so the vendor flash
 * step 'cat /dev/zero > <partition>' / 'cat /tmp/rootfs > <partition>' can never write data. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    int i, n = 0, log;
    char **na, *elf, *argv0 = NULL, *colon;
    if (argc < 3) {
        static const char m[] = "xl: usage: #!/host/xl <guest-elf> [argv0]\n";
        if (write(2, m, sizeof m - 1) < 0) return 126;
        return 126;
    }
    elf = argv[1];
    colon = strrchr(elf, ':');
    if (colon) { *colon = 0; argv0 = colon + 1; }   /* "/bin/busybox:tar" -> elf + argv0 override */
    log = open("/tmp/xl.log", O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (log >= 0) {
        dprintf(log, "XL %s", argv[1]);
        for (i = 3; i < argc; i++) dprintf(log, " %s", argv[i]);
        dprintf(log, "\n");
        close(log);
    }
    if (argv0 && strcmp(argv0, "cat") == 0) {    /* vendor flash step only: cat /dev/zero|/tmp/rootfs > dev */
        int flash = 0;
        struct stat st;
        for (i = 3; i < argc; i++)
            if (strcmp(argv[i], "/dev/zero") == 0 || strcmp(argv[i], "/tmp/rootfs") == 0) flash = 1;
        if (flash && fstat(1, &st) == 0 && S_ISREG(st.st_mode)) {
            static const char m[] = "xl: [emulation harness] blocked the flash step (cat /dev/zero|/tmp/rootfs > file)\n";
            if (write(2, m, sizeof m - 1) < 0) return 1;
            return 1;
        }
    }
    na = calloc(argc + 4, sizeof(char *));
    na[n++] = "qemu-aarch64"; na[n++] = "-L"; na[n++] = "/";
    if (argv0) { na[n++] = "-0"; na[n++] = argv0; }   /* argv0 override (multi-call binary) */
    na[n++] = elf;                                    /* qemu options must precede the program */
    if (!argv0) { }
    for (i = 3; i < argc; i++) na[n++] = argv[i];
    execv("/host/qemu", na);
    perror("xl: execv");
    return 126;
}
