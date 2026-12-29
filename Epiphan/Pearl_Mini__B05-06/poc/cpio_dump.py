#!/usr/bin/env python3
"""Extract every regular file of a newc cpio archive into an output directory.

usage: python3 -I cpio_dump.py <archive.cpio> <outdir>
"""
import sys
from pathlib import Path

data = Path(sys.argv[1]).read_bytes()
out = Path(sys.argv[2])
off = 0
n = 0
while off + 110 <= len(data):
    hdr = data[off:off + 110]
    if hdr[:6] != b"070701":
        break
    f = lambda i: int(hdr[6 + 8 * i:6 + 8 * (i + 1)], 16)
    mode, size, ns = f(1), f(6), f(11)
    name = data[off + 110:off + 110 + ns - 1].decode("utf-8", "replace")
    body = data[off + 110 + ns:off + 110 + ns + size]
    if name == "TRAILER!!!":
        break
    if (mode & 0o170000) == 0o100000 and name not in (".", ""):
        p = out / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body)
        n += 1
    off += 110 + ns + size
    off = (off + 3) & ~3
print("regular files written:", n)
