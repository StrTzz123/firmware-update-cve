#!/usr/bin/env python3
"""Unpack DCWS-6028-R2 nos.img (zip -> nos.img -> uImage -> gzip Image -> embedded initramfs cpio).

Reads the firmware read-only; writes only under the output directory given as argv[1].
Usage: python3 -I unpack.py <firmware.zip> <out_dir>
"""
import hashlib
import os
import struct
import sys
import zipfile
import zlib
from pathlib import Path

fw = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)


def sha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


print('firmware', fw, sha(fw), fw.stat().st_size)
arch = out / 'archive'
arch.mkdir(exist_ok=True)
with zipfile.ZipFile(fw) as z:
    for i in z.infolist():
        print('zip entry', i.filename, i.file_size, i.date_time)
    z.extractall(arch)

img = next(arch.glob('*_nos.img'))
print('nos.img', img.name, sha(img), img.stat().st_size)
d = img.read_bytes()
print('nos.img header magic', d[:8], 'len_field', hex(struct.unpack('>I', d[0x0c:0x10])[0]),
      'chk', hex(struct.unpack('>I', d[0x10:0x14])[0]), 'board magic', d[0x60:0x69])
u = d[0x100:]
(out / 'uImage').write_bytes(u)
magic, hcrc, time_, size_, load, ep, dcrc, os_, arch_, typ, comp = struct.unpack('>IIIIIIIBBBB', u[:0x20])
name = u[0x20:0x40].rstrip(b'\0')
print('uImage magic', hex(magic), 'size', size_, 'load', hex(load), 'ep', hex(ep), 'dcrc', hex(dcrc),
      'os', os_, 'arch', arch_, 'type', typ, 'comp', comp, 'name', name)
print('uImage data crc32 ok:', zlib.crc32(u[0x40:0x40 + size_]) == dcrc,
      'header crc32 ok:', zlib.crc32(u[:0x04] + b'\0' * 4 + u[0x08:0x40]) == hcrc)
k = zlib.decompressobj(31)
rest = k.unused_data
image = k.decompress(u[0x40:])
print('kernel gzip member complete:', k.eof)
(out / 'Image').write_bytes(image)
print('Image', len(image), sha(out / 'Image'), 'trailing bytes', len(rest))

# embedded initramfs: find gzip members inside the kernel image
found = []
pos = 0
while True:
    i = image.find(b'\x1f\x8b\x08', pos)
    if i < 0:
        break
    try:
        dd = zlib.decompressobj(31)
        raw = dd.decompress(image[i:])
        if dd.eof and len(raw) > 4096:
            found.append((i, len(image) - i - len(dd.unused_data), len(raw), raw[:16]))
            if raw[:6] in (b'070701', b'070702'):
                (out / 'root.cpio').write_bytes(raw)
            pos = i + 8
            continue
    except zlib.error:
        pass
    pos = i + 1
for f in found:
    print('gzip member in Image at', hex(f[0]), 'compressed', f[1], 'unpacked', f[2], f[3])

# newc cpio extractor (device nodes are listed but not created)
root = out / 'rootfs'
root.mkdir(exist_ok=True)
c = (out / 'root.cpio').read_bytes()
n = 0
skipped = []
p = 0
while p + 110 <= len(c):
    assert c[p:p + 6] in (b'070701', b'070702'), c[p:p + 6]
    fld = [int(c[p + 6 + 8 * j:p + 14 + 8 * j], 16) for j in range(13)]
    mode, filesize, namesize = fld[1], fld[6], fld[11]
    name = c[p + 110:p + 110 + namesize - 1].decode('utf-8', 'replace')
    off = p + 110 + namesize
    off = (off + 3) & ~3
    data = c[off:off + filesize]
    nxt = (off + filesize + 3) & ~3
    if name == 'TRAILER!!!':
        break
    n += 1
    typ = mode & 0o170000
    rel = name.lstrip('./')
    if rel.startswith('/') or '..' in rel.split('/'):
        skipped.append(('path', name, oct(mode)))
    elif typ == 0o040000:
        (root / rel).mkdir(parents=True, exist_ok=True)
    elif typ == 0o120000:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        tgt = data.decode('utf-8', 'replace')
        lp = root / rel
        if not lp.exists() and not lp.is_symlink():
            os.symlink(tgt, lp)
    elif typ == 0o100000:
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
        os.chmod(root / rel, (mode & 0o777) | 0o200)
    else:
        skipped.append(('special', name, oct(mode)))
    p = nxt
print('cpio entries', n, 'skipped', len(skipped), skipped[:12])
print('rootfs', root)
