#!/usr/bin/env python3
"""chroot_exec.py <rootfs> [--preload SO] [--env K=V] [--bind HOST:GUEST] -- <program> [args...]

Runs inside `unshare -Urmn` (unprivileged user + mount + network namespace): binds the
requested host device nodes (e.g. /dev/null) into <rootfs>, chroots into it and execs
the host's static x86-64 qemu-aarch64 (expected at <rootfs>/tmp/qemu-aarch64) on the
vendor aarch64 program.  The network namespace is empty, the uid is only root inside
the namespace, and nothing outside <rootfs> is reachable, so the vendor updater and
the attacker script it launches cannot touch the host or the network.
"""
import os
import subprocess
import sys


def main(argv):
    root = argv[1]
    rest = argv[2:]
    env_add, binds = {}, []
    while rest and rest[0] in ("--preload", "--env", "--bind"):
        if rest[0] == "--preload":
            env_add["LD_PRELOAD"] = rest[1]
        elif rest[0] == "--env":
            k, _, v = rest[1].partition("=")
            env_add[k] = v
        else:
            binds.append(rest[1].split(":", 1))
        rest = rest[2:]
    if rest and rest[0] == "--":
        rest = rest[1:]
    for host, guest in binds:
        path = os.path.join(root, guest.lstrip("/"))
        if not os.path.exists(path):
            open(path, "a").close()
        subprocess.check_call(["mount", "--bind", host, path])
    os.chroot(root)
    os.chdir("/")
    env = {"PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "HOME": "/root", "LD_PRELOAD": ""}
    env.update(env_add)
    os.execve(rest[0], rest, env)


if __name__ == "__main__":
    main(sys.argv)
