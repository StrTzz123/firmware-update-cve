/* xh.c -- native (x86-64) exec trampoline for the qemu-user jail of CVE report B07-14.
 *
 * qemu-user 10.2 does not re-exec itself when the guest calls execve(), so a guest
 * process cannot start another vendor program by itself (ENOEXEC).  In the scratch
 * copy of the rootfs the *symlinks* /bin/sh, /usr/bin/id, ... are repointed at a
 * hard link of this binary placed at /tmp/xh/<real path>.  Whenever such a link is
 * executed -- by the host kernel as the interpreter of a "#!/bin/sh" script, or by
 * qemu on behalf of a guest execve -- this trampoline finds the real vendor binary
 * through its own link target and starts it under the static qemu-aarch64:
 *
 *     /tmp/qemu-aarch64 -L / -0 <argv[0]> <real binary> <original args...>
 *
 * The vendor binaries themselves are never modified.
 *
 * build: gcc -static -O2 -o xh xh.c
 */
#include <errno.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#define JAIL "/tmp/xh"                 /* hard links of this program live below this dir */
#define QEMU "/tmp/qemu-aarch64"

/* return the real vendor binary behind the jail link "name", or NULL */
static char *real_target(const char *name, char *buf, size_t len)
{
    char link[PATH_MAX], path[PATH_MAX];
    ssize_t n;
    if (strchr(name, '/')) {
        n = readlink(name, link, sizeof link - 1);
        if (n > 0) {
            link[n] = 0;
            if (!strncmp(link, JAIL "/", sizeof JAIL))
                return strcpy(buf, link + sizeof JAIL);
        }
        return NULL;
    }
    const char *pp = getenv("PATH");
    while (pp && *pp) {
        const char *e = strchr(pp, ':');
        size_t d = e ? (size_t)(e - pp) : strlen(pp);
        if (d && d < sizeof path - strlen(name) - 2) {
            memcpy(path, pp, d);
            path[d] = '/';
            strcpy(path + d + 1, name);
            n = readlink(path, link, sizeof link - 1);
            if (n > 0) {
                link[n] = 0;
                if (!strncmp(link, JAIL "/", sizeof JAIL))
                    return strcpy(buf, link + sizeof JAIL);
            }
        }
        pp = e ? e + 1 : NULL;
    }
    return NULL;
}

int main(int argc, char **argv)
{
    char real[PATH_MAX], arg0[PATH_MAX];
    if (argc < 1 || !argv[0])
        return 126;
    if (!real_target(argv[0], real, sizeof real)) {
        fprintf(stderr, "xh: %s: not a jail link\n", argv[0]);
        return 127;
    }
    /* keep argv[0] absolute so busybox still dispatches on the applet name */
    if (argv[0][0] != '/') {
        const char *pp = getenv("PATH");
        while (pp && *pp) {
            const char *e = strchr(pp, ':');
            size_t d = e ? (size_t)(e - pp) : strlen(pp);
            if (d && d < sizeof arg0 - strlen(argv[0]) - 2) {
                memcpy(arg0, pp, d);
                arg0[d] = '/';
                strcpy(arg0 + d + 1, argv[0]);
                if (!access(arg0, X_OK))
                    break;
            }
            pp = e ? e + 1 : NULL;
        }
    } else {
        strcpy(arg0, argv[0]);
    }
    char *nargv[argc + 8];
    int i = 0, k;
    nargv[i++] = QEMU;
    nargv[i++] = "-L";
    nargv[i++] = "/";
    nargv[i++] = "-0";
    nargv[i++] = arg0;
    nargv[i++] = real;
    for (k = 1; k < argc; k++)
        nargv[i++] = argv[k];
    nargv[i] = NULL;
    execv(QEMU, nargv);
    perror("xh: execv " QEMU);
    return 127;
}
