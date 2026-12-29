#!/usr/bin/env python3
"""jail_exec.py <jailed_rootfs> [--env K=V]... -- <program> [args...]

Runs inside `unshare -Urmnpf` (root in a private user + mount + network + PID namespace):
chroots into the jailed copy of the vendor rootfs and execs the static x86-64 qemu-aarch64
stored at <rootfs>/tmp/qemu-aarch64 on the vendor aarch64 program.  The network namespace is
empty and nothing outside <rootfs> is reachable.
"""
import os
import sys


def main(argv):
    root = argv[1]
    rest = argv[2:]
    env = {"PATH": "/bin:/sbin:/usr/bin:/usr/sbin:/opt/app/bin", "HOME": "/root",
           "LD_LIBRARY_PATH": "/usr/local/lib:/usr/lib:/lib:/opt/app/libs"}
    while rest and rest[0] == "--env":
        k, _, v = rest[1].partition("=")
        env[k] = v
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    if not os.path.exists(os.path.join(root, "dev/null")):
        open(os.path.join(root, "dev/null"), "a").close()
    os.chroot(root)
    os.chdir("/")
    os.execve(rest[0], rest, env)


if __name__ == "__main__":
    main(sys.argv)
