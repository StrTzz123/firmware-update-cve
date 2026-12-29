#!/usr/bin/env python3
"""jail_run.py <jail> [--ro-bind HOST:GUEST] [--bind HOST:GUEST] [--bindfile HOST:GUEST] -- <program> [args...]

Run inside `unshare -Urmnpf --kill-child=SIGKILL` (own mount, network and PID namespaces).  Bind the
requested host files/directories into <jail>, chroot into it and exec the program.  The jail holds only
the firmware's own lib directories (read-only), the patched bdpprog copy, the test image and a static
qemu-arm, so absolute guest paths cannot reach anything outside the job's scratch directory and the
guest sees no host processes.
"""
import os
import subprocess
import sys


def main(argv):
    root = argv[1]
    rest = argv[2:]
    steps = []
    while rest and rest[0] in ("--ro-bind", "--bind", "--bindfile"):
        steps.append((rest[0], rest[1].split(":", 1)))
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    for kind, arg in steps:
        host, guest = arg
        path = os.path.join(root, guest.lstrip("/"))
        if kind == "--bindfile":
            if not os.path.exists(path):
                open(path, "a").close()
        else:
            os.makedirs(path, exist_ok=True)
        try:
            subprocess.check_call(["mount", "--bind", host, path])
        except subprocess.CalledProcessError:
            sys.stderr.write("jail_run: mount --bind %s %s failed - no verdict\n" % (host, path))
            sys.exit(99)
        if kind == "--ro-bind":
            subprocess.check_call(["mount", "-o", "remount,bind,ro", path])
    os.chroot(root)
    os.chdir("/")
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/bin", "HOME": "/root"}
    os.execve(rest[0], rest, env)


if __name__ == "__main__":
    main(sys.argv)
