#!/usr/bin/env python3
"""chroot_exec.py <jail> [--bind HOST:GUEST] [--tmpfs GUESTDIR] [--copy HOST:GUEST] -- <program> [args...]

Run inside `unshare -Urmn --fork --kill-child`: optionally mount a size-limited tmpfs at <jail>/GUESTDIR
and copy files into it (needed for files that the guest `stat()`s: this host's CephFS has 64-bit inode
numbers, which make the vendor glibc-2.15 `stat()` fail with EOVERFLOW), bind the requested host device
nodes (e.g. /dev/null) into <jail>, chroot into it and exec the static x86-64 qemu-arm copied to
<jail>/tmp/qemu-arm on the vendor ARM program.  The jail contains only the vendor rootfs files (plus a
writable copy of /etc), the network namespace is empty and the uid is root only inside the namespace,
so nothing outside <jail> is reachable.
"""
import os
import shutil
import subprocess
import sys


def main(argv):
    root = argv[1]
    rest = argv[2:]
    steps = []
    while rest and rest[0] in ("--bind", "--tmpfs", "--copy"):
        steps.append((rest[0], rest[1].split(":", 1)))
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    for kind, arg in steps:
        if kind == "--bind":
            host, guest = arg
            path = os.path.join(root, guest.lstrip("/"))
            if not os.path.exists(path):
                open(path, "a").close()
            subprocess.check_call(["mount", "--bind", host, path])
        elif kind == "--tmpfs":
            path = os.path.join(root, arg[0].lstrip("/"))
            os.makedirs(path, exist_ok=True)
            subprocess.check_call(["mount", "-t", "tmpfs", "-o", "size=96m", "tmpfs", path])
        elif kind == "--copy":
            host, guest = arg
            shutil.copyfile(host, os.path.join(root, guest.lstrip("/")))
    os.chroot(root)
    os.chdir("/")
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/bin", "HOME": "/root"}
    os.execve(rest[0], rest, env)


if __name__ == "__main__":
    main(sys.argv)
