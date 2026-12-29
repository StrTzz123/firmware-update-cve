#!/usr/bin/env python3
"""Build the lab initramfs for the D-Link DNS-320L full-system emulation (B02-02).

The archive is the vendor rootfs (ext2 ramdisk + SquashFS /usr/local/modules + factory default
config) plus a small /lab tree: the ARM-virt kernel modules, the rdinit script, the NAND
stand-ins and the test firmware images.  Every entry is owned by root.

usage: build_initramfs.py <rootfs> <kernel_modules_dir> <root.sqfs> <lab_dir> <out.cpio>
                           <name>=<hostfile> ...      (extra files stored as /lab/<name>)
"""
import itertools
import os
import stat
import sys

P = os.path
rootfs, kmod, sqfs, labdir, outpath = sys.argv[1:6]
extra = dict(a.split("=", 1) for a in sys.argv[6:])
seq = itertools.count(1)
out = open(outpath, "wb")
n = 0


def pad():
    out.write(b"\0" * (-out.tell() % 4))


def entry(name, mode, content=b"", rdev=(0, 0), mtime=0):
    global n
    raw = name.encode() + b"\0"
    vals = (next(seq), mode, 0, 0, 1, mtime, len(content), 0, 0, rdev[0], rdev[1], len(raw), 0)
    out.write(b"070701" + b"".join(b"%08x" % v for v in vals) + raw)
    pad()
    out.write(content)
    pad()
    n += 1


def put_file(name, path):
    st = os.lstat(path)
    if stat.S_ISREG(st.st_mode):
        entry(name, st.st_mode & 0o777 | stat.S_IFREG, open(path, "rb").read(), mtime=int(st.st_mtime))
    elif stat.S_ISLNK(st.st_mode):
        entry(name, stat.S_IFLNK | 0o777, os.fsencode(os.readlink(path)), mtime=int(st.st_mtime))
    else:
        raise ValueError(path)


# Vendor rootfs, depth first so that parent directories precede their children.
for dirpath, dirnames, filenames in os.walk(rootfs):
    rel = os.path.relpath(dirpath, rootfs)
    if rel != ".":
        entry(rel, os.lstat(dirpath).st_mode & 0o777 | stat.S_IFDIR, mtime=int(os.lstat(dirpath).st_mtime))
    for f in sorted(dirnames + filenames):
        p = os.path.join(dirpath, f)
        if not os.path.isdir(p) or os.path.islink(p):
            put_file(os.path.relpath(p, rootfs), p)
entry("dev", stat.S_IFDIR | 0o755)
entry("dev/console", stat.S_IFCHR | 0o600, rdev=(5, 1))
entry("dev/null", stat.S_IFCHR | 0o666, rdev=(1, 3))
entry("lab", stat.S_IFDIR | 0o755)
entry("lab/shims", stat.S_IFDIR | 0o755)
for m in ("virtio_mmio", "failover", "net_failover", "virtio_net", "virtio-rng", "virtio_console"):
    put_file("lab/" + m + ".ko", P.join(kmod, m + ".ko"))
# The vendor checks the size of this exact SquashFS image before starting lighty_ssl.
if not P.exists(P.join(rootfs, "usr/local/tmp/image.cfs")):
    if not P.isdir(P.join(rootfs, "usr/local/tmp")):
        entry("usr/local/tmp", stat.S_IFDIR | 0o755)
    put_file("usr/local/tmp/image.cfs", sqfs)
made = set()
for dirpath, dirnames, filenames in os.walk(labdir):      # /lab tree: rdinit, guest scripts, shims
    for d in dirnames:
        entry("lab/" + P.relpath(P.join(dirpath, d), labdir), stat.S_IFDIR | 0o755)
    for f in sorted(filenames):
        p = P.join(dirpath, f)
        put_file("lab/" + P.relpath(p, labdir), p)
        made.add("lab/" + P.dirname(P.relpath(p, labdir)))
for name, path in sorted(extra.items()):
    parts = name.split("/")
    for i in range(1, len(parts)):
        d = "lab/" + "/".join(parts[:i])
        if d not in made and not P.isdir(P.join(rootfs, d)):
            entry(d, stat.S_IFDIR | 0o755)
            made.add(d)
    put_file("lab/" + name, path)
entry("TRAILER!!!", 0)
out.close()
print("%d bytes, %d entries" % (n and os.path.getsize(outpath), n))
