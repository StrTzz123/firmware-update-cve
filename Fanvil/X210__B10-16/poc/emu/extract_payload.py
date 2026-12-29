#!/usr/bin/env python3
"""Split a forged X210 image into the files the emulation uses.

usage: python -I extract_payload.py <forged.z> <out dir>

writes <out>/forged-inner.bin   = .z without the 0x60-byte packet header (what the vendor form uploads)
       <out>/forged-root.bin     = the rootfs (UBI) payload, for the in-guest byte comparison in verify.sh
"""
import struct
import sys
from pathlib import Path

b = Path(sys.argv[1]).read_bytes()
ksize = struct.unpack_from(">I", b, 0x70)[0]
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
(out / "forged-inner.bin").write_bytes(b[0x60:])
(out / "forged-root.bin").write_bytes(b[0x100 + ksize:])
print("kernel", hex(ksize), "rootfs", hex(len(b) - 0x100 - ksize), "->", out)
