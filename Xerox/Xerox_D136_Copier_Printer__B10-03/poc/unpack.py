#!/usr/bin/env python3
"""B10-03 unpacker (Python standard library only).

usage: python3 -I unpack.py <Xerox_D136_CopierPrinterSW_35_02_21.zip> <outdir>

Writes into <outdir>:
  D136CP_XC_350221_171006.bin   the upgrade package (zip member)
  rom-fff00000.bin              MiniOS boot ROM, package table entry @0x3F0: 0x80000 bytes -> flash 0xFFF00000
  rom-ffe80000.bin              second 0x80000-byte ROM image, table entry @0x3E4 -> 0xFFE80000
  metadata-ffe80000.bin         table entry @0x3B4 (0x80000 bytes) -> 0xFFE80000
  vx-small.raw                  downLoad.bin: dlID payload (zlib stream at 0x41D), inflated, runs at 0x00010000
  vx-main.raw                   controller main image: gzip member inside the flash image at entry 0xF8000000
"""
import hashlib
import struct
import sys
import zlib
import zipfile
from pathlib import Path

zpath, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
h = hashlib.sha256()
with open(zpath, 'rb') as f:
    for chunk in iter(lambda: f.read(1 << 20), b''):
        h.update(chunk)
print('zip sha256', h.hexdigest(), zpath.stat().st_size)
with zipfile.ZipFile(zpath) as z:
    for i in z.infolist():
        print('  member %s %d bytes' % (i.filename, i.file_size))
    a = z.read('D136CP_XC_350221_171006.bin')
print('bin size', len(a), 'sha256', hashlib.sha256(a).hexdigest())
(out / 'D136CP_XC_350221_171006.bin').write_bytes(a)


def u(p):
    return struct.unpack_from('>I', a, p)[0]


# component chain: every component starts with "DOWNLOAD DATA   " and points to the next one
p = 0x314
for i in range(1, u(0x88) + 1):
    assert a[p:p + 16] == b'DOWNLOAD DATA   '
    tag = a[p + 32:p + 64].replace(b'\0', b'').decode('ascii').strip()
    length, nxt = u(p + 64), u(p + 68)
    off = p + (0xE8 if i == 1 else 0x58)
    print('component %2d header=%#010x data=%#010x len=%#010x %s' % (i, p, off, length, tag))
    p = nxt

# address table inside the component-1 header: (flash address, size, offset relative to file 0x314)
blocks = {}
for t in (0x368, 0x374, 0x380, 0x3B4, 0x3C0, 0x3E4, 0x3F0):
    addr, size, rel = struct.unpack_from('>III', a, t)
    pos = rel + 0x314
    print('table @%#05x: addr=%08x size=%08x file=%#x' % (t, addr, size, pos))
    if t == 0x3B4:
        (out / 'metadata-ffe80000.bin').write_bytes(a[pos:pos + size])
        continue
    if addr == 0xF8000000 and t == 0x380:        # dlID block: extracted below from the record itself
        continue
    blocks.setdefault(addr, a[pos:pos + size])
    if addr in (0xFFE80000, 0xFFF00000):
        (out / ('rom-%08x.bin' % addr)).write_bytes(a[pos:pos + size])


def inflate(name, src, start, wbits):
    dec = zlib.decompressobj(wbits)
    d = dec.decompress(memoryview(src)[start:])
    assert dec.eof
    used = len(src) - start - len(dec.unused_data)
    print('%s: start=%#x compressed=%#x decompressed=%d sha256=%s' % (
        name, start, used, len(d), hashlib.sha256(d).hexdigest()))
    (out / name).write_bytes(d)
    return d


# dlID record at file 0x3FC: tag, data offset, size, additive checksum; zlib stream at 0x41D
tag, ident, size, csum = struct.unpack_from('>4sIII', a, 0x3FC)
print('dlID record @0x3FC: tag=%r data offset=%#x size=%#x checksum=%08x' % (tag, ident, size, csum))
inflate('vx-small.raw', a, 0x3FC + ident + 1, 15)     # +1: byte 0x08 precedes the zlib header (78 9C)

flash = blocks[0xF8000000] + blocks[0xFBA80000]     # controller flash image, base 0xF8000000
entry, gsize = struct.unpack_from('>II', a, 0x5841C88)
print('controller main image: gzip entry=0x%08x size=%#x' % (entry, gsize))
inflate('vx-main.raw', flash, entry - 0xF8000000, 31)
