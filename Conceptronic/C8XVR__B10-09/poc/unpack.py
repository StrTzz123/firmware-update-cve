#!/usr/bin/env python3
"""B10-09 / Conceptronic C8XVR V3.4.88 - offline unpacker for the digicap.dav update package.

usage: python3 -I unpack.py <C8XVR_V3.4.88_20180801.zip> <outdir>

Steps (nothing from the firmware is executed):
  1. unzip -> digicap.dav
  2. carve every CramFS image (magic 0x28CD3D45 at superblock+16) out of the .dav and keep the
     byte ranges between them (package header / partition descriptor blocks) as raw files
  3. extract each CramFS with 7z (needs 7z in PATH, e.g. ~/.conda/envs/iotverify/bin)
  4. uImage -> strip the 64-byte U-Boot header -> find the LZMA "alone" stream inside the zImage
     -> decompress -> kernel Image -> locate the embedded newc CPIO initramfs -> extract rootfs
"""
import hashlib
import lzma
import os
import stat
import struct
import subprocess
import sys
import zipfile
from pathlib import Path

CRAMFS_MAGIC = 0x28CD3D45


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def hexdump(data, base=0, width=16):
    out = []
    for off in range(0, len(data), width):
        chunk = data[off:off + width]
        hx = ' '.join('%02x' % b for b in chunk)
        asc = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        out.append('%08x  %-48s  |%s|' % (base + off, hx, asc))
    return '\n'.join(out)


def find_cramfs(buf):
    """Return [(start, size)] of every CramFS little-endian image in buf.

    cramfs superblock (little-endian): +0 magic 0x28CD3D45, +4 u32 size, +16 "Compressed ROMFS".
    """
    found = []
    pos = 0
    magic = struct.pack('<I', CRAMFS_MAGIC)
    while True:
        pos = buf.find(magic, pos)
        if pos < 0:
            break
        start = pos
        size = struct.unpack('<I', buf[start + 4:start + 8])[0]
        if start % 4 == 0 and 0 < size <= len(buf) - start and buf[start + 16:start + 32] == b'Compressed ROMFS':
            found.append((start, size))
            pos = start + size
        else:
            pos += 4
    return found


def find_lzma_image(zimage):
    """Locate an LZMA-alone stream in the zImage whose output is the kernel Image."""
    for pos, b in enumerate(zimage):
        if b != 0x5D:
            continue
        try:
            dec = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
            raw = dec.decompress(zimage[pos:])
        except lzma.LZMAError:
            continue
        if dec.eof and b'Linux version' in raw[: 64 * 1024] + raw:
            return pos, raw
    return -1, None


def cpio_chain(img, at):
    """Parse a newc CPIO stream starting exactly at `at`; return [(hdr, name, data)], end or None."""
    entries = []
    while img[at:at + 6] == b'070701':
        try:
            fields = [int(img[at + 6 + j * 8:at + 14 + j * 8], 16) for j in range(13)]
        except ValueError:
            return None
        mode, size, namesize = fields[1], fields[6], fields[11]
        if namesize == 0 or namesize > 4096 or size > len(img):
            return None
        name = img[at + 110:at + 110 + namesize - 1]
        pos = (at + 110 + namesize + 3) & ~3
        data = img[pos:pos + size]
        if len(data) != size:
            return None
        at = (pos + size + 3) & ~3
        entries.append((fields, name, data))
        if name == b'TRAILER!!!':
            return entries, at
    return None


def find_initramfs(img):
    """Longest valid CPIO stream in the kernel image: (start, end, entries)."""
    best = None
    pos = 0
    while True:
        pos = img.find(b'070701', pos)
        if pos < 0:
            break
        if pos % 4 == 0:
            res = cpio_chain(img, pos)
            if res and len(res[0]) > 8 and (best is None or len(res[0]) > len(best[2])):
                best = (pos, res[1], res[0])
        pos += 4
    return best


def extract_cpio(entries, dest):
    syms = []
    for fields, name, data in entries:
        if name == b'TRAILER!!!':
            break
        mode, size, rmaj, rmi = fields[1], fields[6], fields[9], fields[10]
        name = os.fsdecode(name)
        p = Path(name)
        if p.is_absolute() or '..' in p.parts:
            raise SystemExit('refusing cpio member ' + name)
        f = dest / p
        if stat.S_ISDIR(mode):
            f.mkdir(parents=True, exist_ok=True)
        elif stat.S_ISREG(mode):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(data)
            f.chmod(0o700 if mode & 0o111 else 0o600)
        elif stat.S_ISLNK(mode):
            syms.append((f, os.fsdecode(data)))
        elif stat.S_ISCHR(mode) or stat.S_ISBLK(mode):
            print('  (skipped device node %s %d:%d)' % (name, rmaj, rmi))
    for f, target in syms:
        if not f.exists() and not f.is_symlink():
            f.symlink_to(target)


def main():
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    zpath, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=False)
    buf = zpath.read_bytes()
    print('zip      %s  %d bytes' % (zpath.name, len(buf)))
    print('sha256   %s' % sha256(buf))
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            print('member   %-16s %d bytes (compressed %d)' % (info.filename, info.file_size, info.compress_size))
        dav = z.read('digicap.dav')
    (out / 'digicap.dav').write_bytes(dav)
    print('dav      %d bytes  sha256 %s' % (len(dav), sha256(dav)))

    parts = find_cramfs(dav)
    print('\n== digicap.dav layout (%d bytes) ==' % len(dav))
    prev = 0
    gaps = []
    for n, (start, size) in enumerate(parts, 1):
        if start > prev:
            gaps.append((prev, start))
        print('  [%-10d..%-10d) %10d  CramFS image %d' % (start, start + size, size, n))
        prev = start + size
    if prev < len(dav):
        gaps.append((prev, len(dav)))
    for g0, g1 in gaps:
        tag = 'package header' if g0 == 0 else ('descriptor block before CramFS %d' % (len([p for p in parts if p[0] > g0]))) if any(p[0] == g1 for p in parts) else 'tail descriptor block'
        print('  [%-10d..%-10d) %10d  %s' % (g0, g1, g1 - g0, tag))
        (out / ('raw_%06x_%d.bin' % (g0, g1 - g0))).write_bytes(dav[g0:g1])
    assert sum(s for _, s in parts) + sum(g1 - g0 for g0, g1 in gaps) == len(dav)

    for n, (start, size) in enumerate(parts, 1):
        pdir = out / ('part%d' % n)
        pdir.mkdir()
        cram = out / ('part%d.cramfs' % n)
        cram.write_bytes(dav[start:start + size])
        rc = subprocess.run(['7z', 'x', '-o' + str(pdir), str(cram)], stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            raise SystemExit('7z failed on %s (rc=%d) - is 7z in PATH?' % (cram, rc))
        print('\n== CramFS %d: %d bytes at 0x%x ==' % (n, size, start))
        for f in sorted(pdir.iterdir()):
            print('  %-20s %10d  %s' % (f.name, f.stat().st_size, sha256(f.read_bytes())[:16]))
        uimage = (pdir / 'uImage').read_bytes()
        off, img = find_lzma_image(uimage[64:])
        print('  uImage: LZMA stream at uImage offset %d -> kernel Image %d bytes' % (off + 64, len(img)))
        (pdir / 'Image').write_bytes(img)
        banner = img[img.find(b'Linux version'):].split(b'\x00')[0].decode('latin1')
        print('  kernel: %s' % banner)
        start_c, end_c, entries = find_initramfs(img)
        print('  initramfs (newc cpio): Image[%d:%d], %d entries' % (start_c, end_c, len(entries)))
        (pdir / 'initramfs.cpio').write_bytes(img[start_c:end_c])
        rdir = out / ('rootfs%d' % n)
        rdir.mkdir()
        extract_cpio(entries, rdir)
        print('  rootfs: %s' % rdir)
    print('\ndone -> %s' % out)


if __name__ == '__main__':
    main()
