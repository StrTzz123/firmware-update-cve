#!/usr/bin/env python3
"""Unpack "Update v.1.59.zip" (FiberFox Mini-4S) with the Python standard library only.

  <out>/pkg/F9_sw_D19.bin, <out>/pkg/res.zip        outer ZIP entries (CRC-checked)
  <out>/sections/<name>                             payload of each of the 6 sections
  <out>/rootfs/                                     initramfs rootfs from the kernel uImage

Container layout: 0x38-byte header (6 version slots + "MINI4S"), then six sections
[u32 total][payload (total-12)][u32 payload_len][8-byte version]:
boot.bin (AT91Bootstrap 3.4), image.bin (uImage, Linux 2.6.30 + newc initramfs),
f9chip.bin (FPGA bitstream), linuxcom, appmain (ARM ELF, unstripped), Default.par.
The initramfs starts at file offset 0x1B640 of image.bin.

usage: unpack_fw.py <firmware.zip> <outdir>
"""
import sys, os, zipfile, struct, hashlib, stat

src, out = sys.argv[1], sys.argv[2]
NAMES = ['boot.bin', 'image.bin', 'f9chip.bin', 'linuxcom', 'appmain', 'Default.par']
SLOT = {'boot.bin': 0x00, 'image.bin': 0x08, 'appmain': 0x10, 'Default.par': 0x18, 'f9chip.bin': 0x20, 'linuxcom': 0x28}
os.makedirs(os.path.join(out, 'pkg'), exist_ok=True)
os.makedirs(os.path.join(out, 'sections'), exist_ok=True)

z = zipfile.ZipFile(src)
print('zip sha256 %s' % hashlib.sha256(open(src, 'rb').read()).hexdigest())
for i in z.infolist():
    data = z.read(i)                               # raises on a CRC mismatch
    p = os.path.join(out, 'pkg', os.path.basename(i.filename))
    open(p, 'wb').write(data)
    print('zip entry %-16r %9d bytes  sha256=%s' % (i.filename, len(data), hashlib.sha256(data).hexdigest()))

b = open(os.path.join(out, 'pkg', 'F9_sw_D19.bin'), 'rb').read()
hdr = b[:0x38]
print('header %r machine=%r' % (hdr[:0x30], hdr[0x30:].rstrip(b'\0')))
off, k = 0x38, 0
while off < len(b):
    (total,) = struct.unpack_from('<I', b, off)
    payload = b[off + 4: off + 4 + total - 12]
    inner, = struct.unpack_from('<I', b, off + 4 + total - 12)
    assert inner == len(payload)
    name = NAMES[k]
    open(os.path.join(out, 'sections', name), 'wb').write(payload)
    print('section %d @0x%08x total=0x%-8x payload=%-9d version=%-6s header slot 0x%02x=%-6s %s  sha256=%s' % (
        k, off, total, len(payload), b[off + total - 4: off + total].rstrip(b'\0').decode(), SLOT[name],
        hdr[SLOT[name]:SLOT[name] + 8].rstrip(b'\0').decode(), name, hashlib.sha256(payload).hexdigest()))
    off += 4 + total; k += 1
print('end 0x%x == file size 0x%x, %d sections' % (off, len(b), k))

# ---- initramfs (newc) inside image.bin ----
img = open(os.path.join(out, 'sections', 'image.bin'), 'rb').read()
root = os.path.realpath(os.path.join(out, 'rootfs'))
os.makedirs(root, exist_ok=True)
b2, off, n, kinds = img, img.find(b'070701'), 0, {}
assert b2[:4] == b'\x27\x05\x19\x56' and off > 0
a4 = lambda x: (x + 3) & ~3
while True:
    assert b2[off:off + 6] == b'070701', off
    f = [int(b2[off + 6 + 8 * i: off + 14 + 8 * i], 16) for i in range(13)]
    mode, nlink, size, nsz = f[1], f[4], f[6], f[11]
    name = b2[off + 110: off + 110 + nsz - 1].decode('utf-8', 'replace')
    d = a4(off + 110 + nsz); nxt = a4(d + size)
    if name == 'TRAILER!!!':
        break
    n += 1
    kind = ('dir' if stat.S_ISDIR(mode) else 'symlink' if stat.S_ISLNK(mode) else 'file')
    kinds[kind] = kinds.get(kind, 0) + 1
    parts = [p for p in name.split('/') if p not in ('', '.', '..')]
    dst = os.path.join(root, *parts)
    assert os.path.realpath(os.path.dirname(dst)).startswith(root)
    if kind == 'dir':
        os.makedirs(dst, exist_ok=True)
    elif kind == 'symlink':
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if not os.path.lexists(dst):
            os.symlink(b2[d:d + size].rstrip(b'\0').decode(), dst)
    elif os.path.isfile(dst) or not os.path.lexists(dst):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as fp:
            fp.write(b2[d:d + size])
        os.chmod(dst, mode & 0o7777)
    off = nxt
print('initramfs @0x%x..0x%x of image.bin: %d entries %s -> %s' % (img.find(b'070701'), nxt, n, kinds, root))
