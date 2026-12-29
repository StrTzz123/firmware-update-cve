#!/usr/bin/env python3
"""Dump the fwtool metadata trailer of an OpenWrt sysupgrade image (read-only).
usage: python3 -I trailer.py <image> [more images...]
"""
import struct, sys
for p in sys.argv[1:]:
    d = open(p, 'rb').read()
    n = len(d)
    print("== %s\nfile size %d (0x%x)" % (p, n, n))
    tr = d[-16:]
    magic = tr[:8]
    version = struct.unpack("<I", tr[8:12])[0]
    length = struct.unpack(">I", tr[12:16])[0]
    print("trailer @0x%x: magic %s version %d metadata_length %d" % (n - 16, magic.hex(), version, length))
    assert magic == bytes.fromhex("465778301a8921bf"), "not an fwtool trailer"
    meta = d[n - 16 - length:n - 16]
    print("metadata @0x%x (%d bytes):" % (n - 16 - length, length))
    print(meta.decode('utf-8', 'replace'))
    print("last 32 bytes hex:", d[-32:].hex(" "))
