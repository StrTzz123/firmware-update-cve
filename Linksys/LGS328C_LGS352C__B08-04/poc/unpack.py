#!/usr/bin/env python3
"""Std-lib-only unpacker for Linksys LGS328C / LGS352C firmware 1.00.01.02 (B08-04).

Layout (all multi-byte header fields big-endian):
  <file>            64-byte Belkin/Linksys "CreateImage" header + POSIX tar
  image/series_vmlinux.bix
                    64-byte Realtek header (magic 0x93000000) + LZMA-alone -> Linux 3.18.24 kernel
  vmlinux.bin@0x419988
                    one gzip stream holding a newc cpio initramfs (the rootfs)

Usage:  python3 -I unpack.py <firmware.imag> <out_dir>

Creates <out_dir>/header.txt, <out_dir>/pkg/ (tar contents), <out_dir>/vmlinux.bin,
<out_dir>/root.cpio and <out_dir>/rootfs/ (regular files, dirs and symlinks only --
device nodes are listed in <out_dir>/cpio_manifest.txt but not created).
"""
import io
import lzma
import os
import struct
import sys
import tarfile
import zlib

HDR = 64
ROOTFS_GZIP_OFF = 0x419988


def parse_header(h):
    # Field offsets are those read by the vendor bin/CreateImage (check_file_crc32 0x403860:
    # word 0 = magic, word 4 = header CRC, word 0x18 = data CRC; print_image_header 0x401adc).
    def u32(o):
        return struct.unpack('>I', h[o:o + 4])[0]

    def s(o, n):
        return h[o:o + n].split(b'\0')[0].decode('latin1')

    return [
        'magic        0x%08x  @0x00' % u32(0x00),
        'header_crc   0x%08x  @0x04  (vendor crc32 of the 64 header bytes, this field zeroed)' % u32(0x04),
        'date         0x%08x  @0x08' % u32(0x08),
        'filesize     0x%08x  @0x0c  (%d)' % (u32(0x0c), u32(0x0c)),
        'company      %-8s  @0x10' % (s(0x10, 8) + ' ' * 8),
        'data_crc     0x%08x  @0x18  (vendor crc32 of the payload)' % u32(0x18),
        'version      %02d.%02d.%02d.%02d @0x1c' % tuple(h[0x1c:0x20]),
        'module       %-16s @0x20' % s(0x20, 16),
        'model        %-16s @0x30 (raw bytes %s)' % (s(0x30, 16), h[0x30:0x40].hex()),
    ]


def cpio_iter(buf):
    off = 0
    n = len(buf)
    while off + 110 <= n:
        if buf[off:off + 6] != b'070701':
            # skip zero padding
            if buf[off:off + 110].strip(b'\0') == b'':
                off += 4
                continue
            raise ValueError('bad cpio magic at 0x%x: %r' % (off, buf[off:off + 16]))
        f = [int(buf[off + 6 + 8 * i:off + 14 + 8 * i], 16) for i in range(13)]
        mode, filesize, namesize = f[1], f[6], f[11]
        name = buf[off + 110:off + 110 + namesize - 1].decode('latin1')
        data_off = (off + 110 + namesize + 3) & ~3
        data = buf[data_off:data_off + filesize]
        off = (data_off + filesize + 3) & ~3
        if name == 'TRAILER!!!':
            break
        yield name, mode, filesize, data


def safe_join(root, name):
    name = name.lstrip('/')
    parts = [p for p in name.split('/') if p not in ('', '.')]
    if any(p == '..' for p in parts):
        raise ValueError('unsafe path %r' % name)
    return os.path.join(root, *parts), (not parts[-1:] or name.endswith('/'))


def main():
    fw, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    blob = open(fw, 'rb').read()
    lines = ['file: %s' % fw, 'size: %d' % len(blob), ''] + parse_header(blob[:HDR])
    hdr_filesize = struct.unpack('>I', blob[0x0c:0x10])[0]
    lines.append('payload (file - 64): %d ; header filesize field: %d ; equal: %s'
                 % (len(blob) - HDR, hdr_filesize, len(blob) - HDR == hdr_filesize))
    lines.append('')
    lines += ['0x00: ' + ' '.join('%02x' % b for b in blob[0:16]),
              '0x10: ' + ' '.join('%02x' % b for b in blob[16:32]),
              '0x20: ' + ' '.join('%02x' % b for b in blob[32:48]),
              '0x30: ' + ' '.join('%02x' % b for b in blob[48:64])]
    open(os.path.join(out, 'header.txt'), 'w').write('\n'.join(lines) + '\n')

    # 1. tar payload
    pkg = os.path.join(out, 'pkg')
    os.makedirs(pkg, exist_ok=True)
    tf = tarfile.open(fileobj=io.BytesIO(blob[HDR:]), mode='r:')
    man = []
    for m in tf.getmembers():
        man.append('%s %8d %s' % (oct(m.mode), m.size, m.name))
        if m.isfile():
            dst, _ = safe_join(pkg, m.name)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as fh:
                fh.write(tf.extractfile(m).read())
            os.chmod(dst, m.mode & 0o777)
    open(os.path.join(out, 'tar_manifest.txt'), 'w').write('\n'.join(man) + '\n')

    # 2. bix -> kernel
    bix = open(os.path.join(pkg, 'image', 'series_vmlinux.bix'), 'rb').read()
    kern = lzma.decompress(bix[HDR:], format=lzma.FORMAT_ALONE)
    open(os.path.join(out, 'vmlinux.bin'), 'wb').write(kern)

    # 3. kernel-embedded initramfs
    # one gzip member (zlib wbits=31); GzipFile would try to read a second member
    d = zlib.decompressobj(31)
    tail = kern[ROOTFS_GZIP_OFF:]
    cpio = d.decompress(tail)
    if not d.eof or cpio[:6] != b'070701':
        raise ValueError('initramfs gzip member at 0x%x not parsed' % ROOTFS_GZIP_OFF)
    print('initramfs member: %d compressed bytes -> %d bytes'
          % (len(tail) - len(d.unused_data), len(cpio)))
    open(os.path.join(out, 'root.cpio'), 'wb').write(cpio)

    rootfs = os.path.join(out, 'rootfs')
    os.makedirs(rootfs, exist_ok=True)
    man = ['entries (name mode size); device nodes are listed only']
    counts = {'f': 0, 'd': 0, 'l': 0, 'dev': 0}
    for name, mode, size, data in cpio_iter(cpio):
        kind = mode & 0o170000
        rel = name.rstrip('/')
        if kind == 0o040000:
            dst, _ = safe_join(rootfs, rel)
            os.makedirs(dst, exist_ok=True)
            counts['d'] += 1
            man.append('d %06o %8d %s' % (mode, size, name))
        elif kind == 0o120000:
            dst, _ = safe_join(rootfs, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            target = data.split(b'\0')[0].decode('latin1')
            if os.path.lexists(dst):
                os.unlink(dst)
            os.symlink(target, dst)
            counts['l'] += 1
            man.append('l %06o %8d %s -> %s' % (mode, size, name, target))
        elif kind == 0o100000:
            dst, _ = safe_join(rootfs, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with open(dst, 'wb') as fh:
                fh.write(data)
            os.chmod(dst, (mode & 0o777) or 0o644)
            counts['f'] += 1
            man.append('f %06o %8d %s' % (mode, size, name))
        else:
            counts['dev'] += 1
            man.append('? %06o %8d %s (not created)' % (mode, size, name))
    open(os.path.join(out, 'cpio_manifest.txt'), 'w').write('\n'.join(man) + '\n')
    print('payload=%d header.filesize=%d' % (len(blob) - HDR, hdr_filesize))
    print('bix=%d kernel=%d cpio=%d' % (len(bix), len(kern), len(cpio)))
    print('rootfs entries: files=%d dirs=%d symlinks=%d device-nodes-skipped=%d'
          % (counts['f'], counts['d'], counts['l'], counts['dev']))


if __name__ == '__main__':
    main()
