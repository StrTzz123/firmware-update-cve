#!/usr/bin/env python3
"""Extract fwcore.cfx from the DFL-870 upgrade image and decompress it to a PE32 file.

usage: extract_fwcore.py <upgrade.img> <out_dir>
  <out_dir>/secs/   top-level FPKG sections (read-only extraction)
  <out_dir>/ext/fwcore.pe   bzip2-compressed cfx payload -> PE32 i386 image
"""
import sys, os, struct, bz2
src, out = sys.argv[1], sys.argv[2]
d = open(src, 'rb').read()
assert d[:4] == b'FPKG'
os.makedirs(os.path.join(out, 'secs'), exist_ok=True)
os.makedirs(os.path.join(out, 'ext'), exist_ok=True)
p = struct.unpack('>I', d[8:12])[0]            # header length (12-byte header + TLVs)
while p + 28 <= len(d):
    assert d[p + 3:p + 5] == b'\x1c\x01', hex(p)
    ln = int.from_bytes(d[p + 9:p + 12], 'big')
    name = d[p + 12:p + 28].rstrip(b'\0').decode('latin1')
    data = d[p + 28:p + 28 + ln]
    open(os.path.join(out, 'secs', name), 'wb').write(data)
    if name == 'fwcore.cfx':
        assert data[:5] == bytes.fromhex('000e0f0c02')
        body = data[struct.unpack('>I', data[8:12])[0]:]
        pe = bz2.decompress(body)
        open(os.path.join(out, 'ext', 'fwcore.pe'), 'wb').write(pe)
        print("fwcore.cfx: section at 0x%X, %d bytes -> %d-byte PE32 (starts with %r)" % (p, ln, len(pe), pe[:2]))
    p += 28 + ln
print("sections written to", os.path.join(out, 'secs'))
