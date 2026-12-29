#!/usr/bin/env python3
"""B09-02 (WTI VMR v4.08) - static re-verification of the container facts (Python stdlib only).

usage: python3 -I verify_static.py <firmware.img> [<forged.img> ...]

Prints, for every image: uImage header fields, CRC32 checks, the sub-image table and the seven
16-byte WTI trailer fields, and whether the stored MD5 equals MD5(everything before that field).
"""
import hashlib
import struct
import sys
import zlib


def show(path):
    d = open(path, "rb").read()
    magic, hcrc, t, size, load, ep, dcrc, os_, arch, typ, comp = struct.unpack_from(">7I4B", d, 0)
    name = d[32:64].split(b"\0")[0].decode("latin1")
    table = struct.unpack_from(">4I", d, 64)
    print(f"== {path}")
    print(f"   size {len(d)}  sha256 {hashlib.sha256(d).hexdigest()}")
    print(f"   uImage: magic 0x{magic:08x} type {typ} (multi-file) os {os_} arch {arch} comp {comp} "
          f"name {name!r} ih_size {size}")
    ok_h = hcrc == zlib.crc32(d[:4] + b"\0" * 4 + d[8:64]) & 0xFFFFFFFF
    ok_d = dcrc == zlib.crc32(d[64:64 + size]) & 0xFFFFFFFF
    print(f"   ih_hcrc 0x{hcrc:08x} ({'ok' if ok_h else 'BAD'})   ih_dcrc 0x{dcrc:08x} ({'ok' if ok_d else 'BAD'})"
          f"   -> keyless CRC32 only")
    print(f"   sub-image table (0x40): {[hex(x) for x in table]}  data starts at 0x50, "
          f"trailer at 0x{64 + size:x} ({len(d) - 64 - size} bytes)")
    off = 80
    for n, (part, want) in enumerate(zip(("zImage.gz", "ramdisk.gz", "board.dtb"), table)):
        if want == 0:
            break
        kind = "gzip " if d[off:off + 2] == b"\x1f\x8b" else "raw  "
        print(f"   [{n}] {part:<11} offset 0x{off:<8x} stored {want:<9} {kind}")
        off += (want + 3) & ~3
    t = d[-112:]
    print("   WTI trailer (7 x 16 bytes):")
    for i in range(0, 112, 16):
        f = t[i:i + 16]
        shown = f.hex() if i == 80 else repr(f.decode("latin1"))
        print(f"     trailer[{i:3d}] @0x{len(d) - 112 + i:x}  {shown}")
    calc = hashlib.md5(d[:-32]).hexdigest()
    stored = t[80:96].hex()
    print(f"   MD5(file[:-32]) = {calc}   stored = {stored}   -> {'MATCH' if calc == stored else 'MISMATCH'}")


for p in sys.argv[1:]:
    show(p)
