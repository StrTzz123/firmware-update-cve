#!/usr/bin/env python3
"""B01-09 - build tampered copies of the vendor update image (single byte flips).

Usage: python -I make_tampered.py <original.image> <out_dir>

Every output is a copy of the original tar in which exactly ONE byte of ONE member
was changed (XOR 0x01).  The tar headers, member sizes and the 128-byte
./var/signature member are left untouched, i.e. the attacker model is
"modify payload, keep the vendor signature".
"""
import hashlib
import os
import sys

src, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
b = bytearray(open(src, "rb").read())

# walk the tar to find member data offsets
members = {}
off = 0
while off + 512 <= len(b):
    hdr = b[off:off + 512]
    if hdr == b"\0" * 512:
        break
    name = hdr[:100].split(b"\0")[0].decode()
    size = int(hdr[124:136].split(b"\0")[0].strip() or b"0", 8)
    typ = hdr[156:157]
    if typ in (b"0", b"\0"):
        members[name] = (off + 512, size)
    off += 512 + ((size + 511) // 512) * 512


def tamper(name, delta, tag):
    data_off, size = members[name]
    pos = data_off + delta
    assert 0 <= delta < size
    t = bytearray(b)
    t[pos] ^= 0x01
    dst = os.path.join(out, tag + ".image")
    with open(dst, "wb") as f:
        f.write(t)
    print("%-28s member=%s data@0x%x flipped byte at file offset 0x%x (%r -> %r) sha256=%s"
          % (os.path.basename(dst), name, data_off, pos, bytes(b[pos:pos + 1]), bytes(t[pos:pos + 1]),
             hashlib.sha256(t).hexdigest()))
    return pos


tamper("./var/install", 0x400, "tampered_install_1byte")
tamper("./var/tmp/filesystem.image", 0x100000, "tampered_filesystem_1byte")
tamper("./var/tmp/kernel.image", 0x8000, "tampered_kernel_1byte")
