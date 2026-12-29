#!/usr/bin/env python3
"""B06-26 Digitus DN-651154 V3.0.6.1 - unpack the .trx with the Python stdlib only.

Layer 1: U-Boot legacy uImage (64-byte header, big-endian) -> LZMA (alone) kernel image
Layer 2: inside the kernel image, at file offset 0x38c0d8, an LZMA (alone) newc CPIO (initramfs)

usage: python3 -I unpack.py <firmware.trx> <work_dir>
writes <work_dir>/kernel.bin, <work_dir>/initramfs.cpio, <work_dir>/rootfs/
"""
import lzma, os, stat, struct, sys, zlib
from pathlib import Path

fw = Path(sys.argv[1]); work = Path(sys.argv[2]); rootfs = work / 'rootfs'
work.mkdir(parents=True, exist_ok=True); rootfs.mkdir(exist_ok=True)
s = fw.read_bytes()

# ---- layer 1: uImage header -------------------------------------------------
magic, hcrc, tm, size, load, entry, dcrc = struct.unpack('>7I', s[:28])
name = s[32:64].split(b'\0')[0].decode('latin1')
assert magic == 0x27051956, 'not a legacy uImage'
hc_ok = zlib.crc32(s[:4] + bytes(4) + s[8:64]) == hcrc
payload = s[64:64 + size]
dc_ok = len(payload) == size and zlib.crc32(payload) == dcrc
print('file          : %s (%d bytes)' % (fw.name, len(s)))
print('uImage magic  : 0x%08x  name=%r  time=0x%x  load=0x%x entry=0x%x' % (magic, name, tm, load, entry))
print('ih_size       : %d   ih_hcrc=0x%08x (%s)   ih_dcrc=0x%08x (%s)' % (size, hcrc, 'OK' if hc_ok else 'BAD', dcrc, 'OK' if dc_ok else 'BAD'))
assert hc_ok and dc_ok
trailer = s[64 + size:]

# ---- layer 1 payload: LZMA kernel --------------------------------------------
d = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
kernel = d.decompress(payload, 256 * 1024 ** 2)
assert d.eof
(work / 'kernel.bin').write_bytes(kernel)
print('kernel.bin    : %d bytes (LZMA at 0x40, %d bytes); bytes after payload: %d' % (len(kernel), len(payload), len(trailer)))
p = kernel.index(b'Linux version ')
print('kernel version: %s' % kernel[p:kernel.index(b'\0', p)].decode('latin1'))

# ---- layer 2: initramfs ------------------------------------------------------
off = 0x38c0d8
d2 = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
cpio = d2.decompress(kernel[off:], 256 * 1024 ** 2)
assert d2.eof and cpio[:6] == b'070701'
(work / 'initramfs.cpio').write_bytes(cpio)
print('initramfs.cpio: %d bytes (LZMA at kernel offset %#x, %d bytes, newc cpio)' % (len(cpio), off, len(kernel) - off - len(d2.unused_data)))

# ---- newc parser -------------------------------------------------------------
pos = 0; n = 0; kinds = {}
while pos < len(cpio):
    assert cpio[pos:pos + 6] == b'070701', 'bad cpio magic at %d' % pos
    f = [int(cpio[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
    mode, filesize, namesize = f[1], f[6], f[11]
    nm = cpio[pos + 110:pos + 110 + namesize - 1].decode('latin1')
    data_off = (pos + 110 + namesize + 3) & ~3
    data = cpio[data_off:data_off + filesize]
    pos = (data_off + filesize + 3) & ~3
    if nm == 'TRAILER!!!':
        break
    n += 1
    ftype = mode & 0o170000
    kinds[hex(ftype)] = kinds.get(hex(ftype), 0) + 1
    parts = [x for x in nm.split('/') if x not in ('', '.', '..')]
    if not parts:
        continue
    tgt = rootfs.joinpath(*parts)
    try:
        if ftype == 0o040000:
            tgt.mkdir(parents=True, exist_ok=True)
        elif ftype == 0o120000:                       # symlink (never followed)
            if not tgt.exists() and not tgt.is_symlink():
                tgt.parent.mkdir(parents=True, exist_ok=True)
                tgt.symlink_to(data.rstrip(b'\0').decode('latin1'))
        elif ftype == 0o100000:
            tgt.parent.mkdir(parents=True, exist_ok=True)
            tgt.write_bytes(data); os.chmod(tgt, mode & 0o7777)
        else:                                          # devices/sockets: skip
            continue
    except (OSError, ValueError) as e:
        print('skip %s: %s' % (nm, e))
print('rootfs        : %d entries extracted to %s  (types: %s)' % (n, rootfs, kinds))
