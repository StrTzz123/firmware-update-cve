#!/usr/bin/env python3
"""B06-06 unpacker (stdlib only): ZIP -> uImage payloads -> gzip kernel -> xz initramfs (newc cpio).

usage: python3 -I unpack.py <firmware.zip> <work_dir>
writes  <work>/zip/..., <work>/kernel.raw, <work>/initramfs.cpio, <work>/rootfs/...
"""
import gzip, lzma, os, stat, struct, sys, zipfile
from pathlib import Path

fw = Path(sys.argv[1])
w = Path(sys.argv[2])
zdir = w / 'zip'
zdir.mkdir(parents=True, exist_ok=True)

with zipfile.ZipFile(fw) as z:
    for i in z.infolist():
        print('ZIP %-40s %9d' % (i.filename, i.file_size))
        z.extract(i, zdir)

names = sorted(p.name for p in zdir.iterdir())
sysname = [n for n in names if n.startswith('system_')][0]
dataname = [n for n in names if n.startswith('data_')][0]
monname = [n for n in names if n.startswith('Monitoring')][0]

k = (zdir / sysname).read_bytes()
print('system uImage header:', k[:64].hex())
print('  magic=%08x hcrc=%08x time=%08d size=%d load=%08x ep=%08x' % struct.unpack('>IIIIII', k[:24]),
      'name=%r' % k[32:64].rstrip(b'\0'))
raw = gzip.decompress(k[64:])
(w / 'kernel.raw').write_bytes(raw)
print('kernel.raw', len(raw), 'gzip trailer isze=%d crc=%08x' % struct.unpack('<II', k[-8:]))

# locate xz streams and pick the one that decompresses to a newc archive
off = 0
found = None
while True:
    off = raw.find(b'\xfd7zXZ\x00', off)
    if off < 0:
        break
    try:
        d = lzma.LZMADecompressor().decompress(raw[off:])
        ok = d.startswith(b'070701')
        print('xz @0x%x -> %d bytes newc=%s' % (off, len(d), ok))
        if ok and found is None:
            found = (off, d)
    except Exception as e:
        print('xz @0x%x -> ERROR %s' % (off, e))
    off += 6
off, cpio = found
(w / 'initramfs.cpio').write_bytes(cpio)
print('initramfs.cpio %d bytes from 0x%x' % (len(cpio), off))

d = (zdir / dataname).read_bytes()
print('data uImage name=%r payload magic=%r' % (d[32:64].rstrip(b'\0'), d[64:68]))
(w / 'data.sq').write_bytes(d[64:])
m = (zdir / monname).read_bytes()
print('Monitoring uImage name=%r payload head=%r' % (m[32:64].rstrip(b'\0'), m[64:80]))
(w / 'monitoring.bin').write_bytes(m[64:])

rootfs = w / 'rootfs'
rootfs.mkdir(exist_ok=True)
pos = 0
count = 0
skipped = []
while pos < len(cpio):
    assert cpio[pos:pos + 6] == b'070701', hex(pos)
    f = [int(cpio[pos + 6 + 8 * i: pos + 14 + 8 * i], 16) for i in range(13)]
    mode, filesize, namesize = f[1], f[6], f[11]
    name = cpio[pos + 110: pos + 110 + namesize].rstrip(b'\0').decode('latin1')
    pos = (pos + 110 + namesize + 3) & ~3
    data = cpio[pos: pos + filesize]
    pos = (pos + filesize + 3) & ~3
    if name == 'TRAILER!!!':
        break
    count += 1
    typ = mode & 0o170000
    p = rootfs / name
    try:
        if typ == 0o040000:
            p.mkdir(parents=True, exist_ok=True)
        elif typ == 0o120000:
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.is_symlink() or p.exists():
                p.unlink()
            os.symlink(data.rstrip(b'\0').decode('latin1'), p)
        elif typ == 0o100000:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            os.chmod(p, mode & 0o7777)
        else:
            skipped.append((name, oct(mode), oct(f[9]), oct(f[10])))
    except Exception as e:
        print('ERR', name, e)
print('rootfs entries: %d files, %d special nodes skipped' % (count, len(skipped)))
for s in skipped:
    print('  special', s)
