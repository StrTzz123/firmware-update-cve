#!/usr/bin/env python3
"""B05-07: slice the HiSilicon SPI-NOR image into its partitions (stdlib only).

Layout (binwalk): 0x0 U-Boot (512K) | 0x80000 uImage kernel (3M) | 0x380000 JFFS2 rootfs.
Usage (read-only on the firmware; jefferson comes from the iotverify conda env):
    python3 poc/unpack_fw.py <firmware.img> _work/x          # -> uboot.bin, uImage.bin, root.jffs2
    jefferson -d _work/rootfs _work/x/root.jffs2            # -> _work/rootfs (813 entries)
"""
import hashlib
import struct
import sys
import zlib
from pathlib import Path

fw = Path(sys.argv[1])
dest = Path(sys.argv[2])
b = fw.read_bytes()
print("size", len(b), "sha256", hashlib.sha256(b).hexdigest())

# uImage header at 0x80000
magic, hcrc, ts, n, addr, ep, dcrc = struct.unpack_from(">7I", b, 0x80000)
h = bytearray(b[0x80000:0x80040])
h[4:8] = bytes(4)
name = bytes(h[32:64]).rstrip(b"\0").decode("latin1")
print("uImage magic %#x name=%r size=%d load=%#x entry=%#x" % (magic, name, n, addr, ep))
print("uImage hdr crc32 ok:", (zlib.crc32(h) & 0xFFFFFFFF) == hcrc,
      "data crc32 ok:", (zlib.crc32(b[0x80040:0x80040 + n]) & 0xFFFFFFFF) == dcrc)

start = 0x380000
assert b[start:start + 2] == b"\x85\x19", "no JFFS2 magic at 0x380000"
(dest / "root.jffs2").write_bytes(b[start:])
(dest / "uboot.bin").write_bytes(b[:0x80000])
(dest / "uImage.bin").write_bytes(b[0x80000:start])
print("wrote root.jffs2", len(b) - start, "bytes")
