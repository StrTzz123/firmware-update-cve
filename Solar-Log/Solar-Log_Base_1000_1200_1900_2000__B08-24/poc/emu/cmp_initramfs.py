#!/usr/bin/env python3
"""List the newc entries of one initramfs, or the differences between two (same layout as build_initramfs.py).

Usage: python3 -I cmp_initramfs.py boot_a.cpio [boot_b.cpio]
"""
import hashlib
import sys


def entries(path):
    b = open(path, "rb").read()
    pos, out = 0, {}
    while True:
        assert b[pos:pos + 6] == b"070701", (path, pos)
        hdr = [int(b[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        size, nsize = hdr[6], hdr[11]
        name = b[pos + 110:pos + 110 + nsize - 1].decode("latin1")
        pos = (pos + 110 + nsize + 3) & ~3
        out[name] = (oct(hdr[1]), hdr[2], hdr[3], size, hashlib.sha256(b[pos:pos + size]).hexdigest())
        pos = (pos + size + 3) & ~3
        if name == "TRAILER!!!":
            return out


a = entries(sys.argv[1])
if len(sys.argv) == 2:
    for n, v in sorted(a.items()):
        print("%-7s %5d:%-3d %9d %s  %s" % (v[0], v[1], v[2], v[3], v[4][:16], n))
else:
    b = entries(sys.argv[2])
    print("entries: %s=%d  %s=%d" % (sys.argv[1], len(a), sys.argv[2], len(b)))
    print("only in", sys.argv[1], ":", sorted(set(a) - set(b)))
    print("only in", sys.argv[2], ":", sorted(set(b) - set(a)))
    print("differing common entries:", sorted(n for n in a if n in b and a[n] != b[n]))
