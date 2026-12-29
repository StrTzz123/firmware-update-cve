/* xh.c - static x86-64 launcher used as "#!" interpreter of shim scripts inside the qemu-arm jail
 * (B14-08, D-Link DNS-327L).  This qemu-user build has no binfmt_misc, so a guest process cannot
 * execve() another guest ELF (ENOEXEC).  Shebang form:   #!/xh /bin/busybox:sh
 * The host kernel starts xh, which hands the command to the real guest binary under qemu-arm:
 *   qemu-arm -L / [-0 <argv0>] <guest-ELF> <args...>
 * Only the exec hand-off is bridged - the vendor binaries themselves run unmodified.
 * Every hand-off is logged to /ev/xh.log; reboot/poweroff/init/mcu_upgrade are refused. */
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static const char *const deny[] = { "reboot", "halt", "poweroff", "shutdown", "init", "mcu_upgrade", 0 };

int main(int argc, char **argv)
{
    int i, n = 0, log; char **na, *elf, *argv0 = NULL, *colon, *base;
    if (argc < 3) {
        static const char m[] = "xh: usage: #!/xh <guest-elf>[:argv0]\n";
        if (write(2, m, sizeof m - 1) < 0) return 126;
        return 126;
    }
    elf = argv[1];
    colon = strrchr(elf, ':');
    if (colon) { *colon = 0; argv0 = colon + 1; }        /* "/bin/busybox:sh" -> elf + argv0 */
    log = open("/ev/xh.log", O_WRONLY | O_APPEND | O_CREAT, 0644);
    if (log >= 0) {
        dprintf(log, "XH hand-off: %s", elf);
        for (i = 3; i < argc; i++) dprintf(log, " [%s]", argv[i]);
        dprintf(log, "\n");
        close(log);
    }
    base = strrchr(elf, '/'); base = base ? base + 1 : elf;
    for (i = 0; deny[i]; i++)
        if (strcmp(base, deny[i]) == 0) {
            dprintf(2, "xh: [emulation harness] refused to hand off %s\n", base);
            return 1;
        }
    na = calloc(argc + 8, sizeof(char *));
    na[n++] = "qemu-arm"; na[n++] = "-L"; na[n++] = "/";
    if (argv0) { na[n++] = "-0"; na[n++] = argv0; }       /* argv0 override (busybox multi-call) */
    na[n++] = elf;                                        /* qemu options must precede the program */
    for (i = 3; i < argc; i++) na[n++] = argv[i];
    na[n] = NULL;
    execv("/tmp/qemu-arm", na);
    dprintf(2, "xh: execv /tmp/qemu-arm failed: errno %d\n", errno);
    return 126;
}
