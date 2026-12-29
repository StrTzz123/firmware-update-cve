#!/usr/bin/env python3
"""image_info.py <image>  -- sha256 / size / md5 over [0, CHECKSUM_HEADER) / shipped trailer of a .RUF."""
import hashlib
import sys

d = open(sys.argv[1], "rb").read()
h = d.rfind(b"CHECKSUM_HEADER")
print(f"# image sha256 {hashlib.sha256(d).hexdigest()}  size {len(d)}  CHECKSUM_HEADER @ " + (f"0x{h:x}" if h >= 0 else "(not found)"))
if h >= 0:
    print(f"# md5(image[0:0x{h:x}]) = {hashlib.md5(d[:h]).hexdigest()}   shipped trailer: {d[h:].decode('latin1')!r}")
