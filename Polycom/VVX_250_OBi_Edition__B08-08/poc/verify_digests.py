#!/usr/bin/env python3
"""Recompute the Skyline_FW_PKG0 manifest digests of the Polycom VVX 250 OBi Edition
package exactly as root/obi/obiapp 0x6c574 (header) and 0x6c6cc (section) do.
Static analysis only: the package is opened read-only, nothing is executed.

usage: python3 verify_digests.py /path/to/OBi_Edition-6-4-3-10072.fw
"""
import hashlib, struct, sys, zlib, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forge_manifest import SALT, SBOX, header_digest, section_digest, u32

fw = open(sys.argv[1], "rb").read()
print("package            : %s (%d bytes) magic=%r" % (os.path.basename(sys.argv[1]), len(fw), fw[:15]))
print("salt1 (obiapp .data 0x5754e8, strlen=%d): %r" % (len(SALT), SALT))
w = u32(fw, 0x3c)
print("salt2 (obiapp .rodata 0x2d7e6f+sel): len=%d selector=%d  (hdr[0x3c]=0x%08x)" % (w & 0x7f, (w >> 1) & 0x80, w))
print("header digest @0x28: stored=%s recomputed=%s match=%s"
      % (fw[0x28:0x38].hex(), header_digest(fw).hex(), header_digest(fw) == fw[0x28:0x38]))
n = u32(fw, 0x80)
for i in range(n):
    e = 0xc0 + 0x40 * i
    off, dst, size = u32(fw, e + 4), u32(fw, e + 8), u32(fw, e + 0xc)
    sec = fw[off:off + size]
    print("section %d type=%d offset=0x%06x flash_dst=0x%08x size=0x%x" % (i, fw[e], off, dst, size))
    print("   digest @preamble+0x20: stored=%s recomputed=%s match=%s"
          % (sec[0x20:0x30].hex(), section_digest(sec).hex(), section_digest(sec) == sec[0x20:0x30]))
    print("   manifest MD5 @entry+0x10 == plain MD5(section body): %s"
          % (hashlib.md5(sec[0x40:]).digest() == fw[e + 0x10:e + 0x20]))
    if fw[e + 1] == 1:
        img = zlib.decompress(sec[0x44:])
        tag = img[0x60:0x258].split(b"\0")[0].decode()
        print("   signed image header (inside the body): %s" % tag[tag.index("Checksum"):][:118] + "...")
        print("   signature covers the %d-byte image only; manifest (type/offset/size/flash_dst) is outside" % len(img))
