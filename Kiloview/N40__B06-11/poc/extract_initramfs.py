#!/usr/bin/env python3
"""Extract the vendor initramfs (newc cpio, from boot/rootfs.cpio.gz.u-boot behind its 64-byte u-boot header)
into a directory, e.g. to run the vendor kilofirm with `qemu-arm -L <dir>` (see kilofirm_evidence.sh).

usage: python3 -I extract_initramfs.py <initramfs.cpio> <dest_dir>
Only regular files, directories and symlinks are created; device nodes are skipped."""
import os
import stat
import sys

src, dst = sys.argv[1], sys.argv[2]
d = open(src, "rb").read()
os.makedirs(dst, exist_ok=True)
off, n = 0, {"reg": 0, "dir": 0, "lnk": 0, "skip": 0}
while True:
    assert d[off:off + 6] == b"070701", "bad cpio magic at %d" % off
    f = [int(d[off + 6 + 8 * i:off + 14 + 8 * i], 16) for i in range(13)]
    mode, filesize, namesize = f[1], f[6], f[11]
    name = d[off + 110:off + 110 + namesize - 1].decode()
    if name == "TRAILER!!!":
        break
    doff = off + ((110 + namesize + 3) & ~3)
    data = d[doff:doff + filesize]
    name = name.lstrip("./") or "."
    assert ".." not in name.split("/")
    p = os.path.join(dst, name)
    if stat.S_ISREG(mode):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as fh:
            fh.write(data)
        os.chmod(p, mode & 0o7777)
        n["reg"] += 1
    elif stat.S_ISDIR(mode):
        os.makedirs(p, exist_ok=True)
        n["dir"] += 1
    elif stat.S_ISLNK(mode):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if not os.path.lexists(p):
            os.symlink(data.decode(), p)
        n["lnk"] += 1
    else:
        n["skip"] += 1
    off = doff + ((filesize + 3) & ~3)
print("extracted", n, "->", dst)
