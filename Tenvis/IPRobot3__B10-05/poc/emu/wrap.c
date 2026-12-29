/* x86-64 host binary used for every userland entry point inside the jail (bin/sh, bin/rm, ...):
 * the guest (ARM) code hands the command to execve(); this native wrapper replaces the emulator
 * process and re-enters qemu with the armel busybox applet named by argv[0].  It stands in for a
 * kernel binfmt_misc registration, nothing else. */
#include <stdio.h>
#include <string.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    const char *p = strrchr(argv[0], '/');
    char *nargv[512];
    int i, n = 0;
    p = p ? p + 1 : argv[0];
    nargv[n++] = "busybox";
    nargv[n++] = "-L";
    nargv[n++] = "/";
    nargv[n++] = "/bin/busybox";
    nargv[n++] = (char *)p;
    for (i = 1; i < argc && n < 500; i++) nargv[n++] = argv[i];
    nargv[n] = NULL;
    execv("/qemu-arm", nargv);
    perror("wrap: execv /qemu-arm");
    return 126;
}
