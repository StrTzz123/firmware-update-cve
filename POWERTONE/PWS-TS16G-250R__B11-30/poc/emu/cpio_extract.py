#!/usr/bin/env python3
"""Minimal SVR4 newc cpio extractor (skips device nodes: no mknod permission on host)."""
import os, sys
src, dst = sys.argv[1], sys.argv[2]
d = open(src, "rb").read()
i = 0; n = 0; skipped = []
while i + 110 <= len(d):
    if d[i:i+6] != b"070701":
        break
    f = lambda k: int(d[i+6+8*k:i+14+8*k], 16)
    mode, size, namesize = f(1), f(6), f(11)
    name = d[i+110:i+110+namesize-1].decode("utf-8", "replace")
    off = i + 110 + namesize
    off = (off + 3) & ~3
    data = d[off:off+size]
    off = (off + size + 3) & ~3
    if name == "TRAILER!!!":
        break
    p = os.path.join(dst, name.lstrip("/"))
    if not os.path.realpath(p).startswith(os.path.realpath(dst)):
        raise SystemExit("path escape: " + name)
    ftype = mode & 0o170000
    if ftype == 0o040000:
        os.makedirs(p, exist_ok=True)
    elif ftype == 0o100000:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)
        os.chmod(p, mode & 0o7777)
        n += 1
    elif ftype == 0o120000:
        os.makedirs(os.path.dirname(p), exist_ok=True)
        if os.path.lexists(p): os.unlink(p)
        # symlink target is stored in a fixed 8-byte NUL-padded field
        os.symlink(data.split(b"\x00")[0].decode(), p)
    elif ftype in (0o020000, 0o060000):
        skipped.append(name)
    i = off
print("regular files:", n, "device nodes skipped:", len(skipped))
