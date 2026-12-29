#!/usr/bin/env python3
"""B06-15 Bivocom TR321 - build test images from the vendor TR321-B image (standard library only).

The image is a 64-byte U-Boot legacy image header followed by the LZMA kernel and, at 0x200000,
the SquashFS root filesystem.  Nothing in it is signed; only the header carries CRC-32 values.

  parse   <vendor.img>                 print the header fields and re-compute both CRC-32 values
  tamper  <vendor.img> <out.img>       flip one byte in the kernel payload and one in the squashfs,
                                       header left untouched (the CRC tool firmware_verify rejects it)
  truncate <vendor.img> <out.img>      keep only the first 1 MiB of the 9.5 MiB file
  rename  <vendor.img> <out.img>       change the image name in the header (negative control)
"""
import struct
import sys
import zlib

HDrlen = 64


def crc32(data):
    return zlib.crc32(data) & 0xFFFFFFFF


def parse(path):
    with open(path, 'rb') as fp:
        data = fp.read()
    if len(data) < HDrlen:
        raise SystemExit('%s: shorter than a uImage header (%d bytes)' % (path, len(data)))
    (magic, hcrc, ts, size, load, ep, dcrc, os_, arch, typ, comp) = struct.unpack_from('>IIIIIIIBBBB', data, 0)
    name = data[32:64].split(b'\0', 1)[0]
    out = {
        'file': path, 'file_bytes': len(data), 'magic': '0x%08X' % magic,
        'header_crc_stored': '0x%08X' % hcrc, 'header_crc_computed': '0x%08X' % crc32(data[:4] + b'\0' * 4 + data[8:HDrlen]),
        'image_size': size, 'data_crc_stored': '0x%08X' % dcrc,
        'data_crc_computed': '0x%08X' % crc32(data[HDrlen:HDrlen + size]) if len(data) >= HDrlen + size else 'n/a (truncated)',
        'name': name.decode('latin1'), 'sha256_prefix': None,
    }
    import hashlib
    out['sha256_prefix'] = hashlib.sha256(data).hexdigest()[:16]
    for key, val in out.items():
        print('%-20s %s' % (key, val))
    return data


def tamper(src, dst):
    data = bytearray(parse(src) and open(src, 'rb').read())
    flips = []
    for off in (0x100000, 0x200000 + 0x1000):          # inside the LZMA kernel / inside the squashfs
        before = data[off]
        data[off] = before ^ 0xFF
        flips.append('0x%06X: %02X -> %02X' % (off, before, data[off]))
    assert data[:HDrlen] == open(src, 'rb').read()[:HDrlen]
    with open(dst, 'wb') as fp:
        fp.write(data)
    print('tampered bytes:', ', '.join(flips), '| header unchanged | wrote %s' % dst)


def truncate(src, dst):
    data = open(src, 'rb').read()
    with open(dst, 'wb') as fp:
        fp.write(data[:1024 * 1024])
    print('kept %d of %d bytes | wrote %s' % (1024 * 1024, len(data), dst))


def rename(src, dst):
    data = bytearray(open(src, 'rb').read())
    old = bytes(data[32:64]).split(b'\0', 1)[0]
    pos = bytes(data[32:64]).index(b'MT7628')             # "1 MIPS MT7628 Linux-3.10.14" -> "1 MIPS XXXXXX Linux-3.10.14"
    data[32 + pos:32 + pos + 6] = b'XXXXXX'
    assert b'MT7628' not in bytes(data[32:64])
    with open(dst, 'wb') as fp:
        fp.write(data)
    print('image name %r -> %r (header CRC %s re-computed: the only field verify_image looks at)' % (
        old.decode('latin1'), bytes(data[32:64]).split(b'\0', 1)[0].decode('latin1'),
        'not'))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    cmd, args = sys.argv[1], sys.argv[2:]
    if cmd == 'parse' and len(args) == 1:
        parse(args[0])
    elif cmd == 'tamper' and len(args) == 2:
        tamper(*args)
    elif cmd == 'truncate' and len(args) == 2:
        truncate(*args)
    elif cmd == 'rename' and len(args) == 2:
        rename(*args)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
