#!/usr/bin/env python3
"""Unpack the Beward B102S update package (FW_BEWARD_3.1.0.0.3.18.zip).

Standard library only.  The ZIP holds two proprietary ``.udx`` archives:

    0x00  u32 magic 0x12345678        0x10  u32 record count
    0x04  u32 0x10                   0x14  u32 total file length (incl. trailer)
    0x08  u32 1                      0x18  u32 part index
    0x0c  u32 0x20 (model flag)      0x3c  u32 magic 0x12345678
    0x40  records of 256 bytes: path[128] u32 size u32 offset u32 mode
    ...   payload (records are stored back to back)
    -64   trailer: u32 magic, u32 0x10, 52 x pad, u32 magic

Usage:  python3 -I unpack_udx.py <zip> <outdir>
"""
import hashlib
import pathlib
import struct
import sys
import tarfile
import zipfile
import zlib

MAGIC = 0x12345678


def parse_udx(data):
    head = struct.unpack_from('<16I', data)
    if head[0] != MAGIC or head[15] != MAGIC:
        raise ValueError('bad header magic %s' % (head[:2],))
    records = []
    for i in range(head[4]):
        name, size, off, mode = struct.unpack_from('<128sIII', data, 64 + 256 * i)
        records.append((name.split(b'\0', 1)[0].decode('ascii'), size, off, mode))
    return head, records


def safe(parent, name):
    name = pathlib.PurePosixPath(name)
    if '..' in name.parts:
        raise ValueError(name)
    # record paths are absolute inside the device ("/bin/busybox") -> relative under <parent>
    return parent.joinpath(*name.parts[1:]) if name.parts[0] == '/' else parent / name


def put(dest, data, mode):
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open('xb') as f:
        f.write(data)
    dest.chmod(mode & 0o777)


def main():
    src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=False)
    print('zip sha256 %s  size %d' % (hashlib.sha256(src.read_bytes()).hexdigest(), src.stat().st_size))
    with zipfile.ZipFile(src) as z:
        for info in z.infolist():
            print('zip entry %-45s %9d bytes' % (info.filename, info.file_size))
        z.extractall(out / 'zip')
    rootfs = out / 'rootfs'
    for j, path in enumerate(sorted((out / 'zip').glob('*.udx'))):
        data = path.read_bytes()
        head, records = parse_udx(data)
        print('\n== %s  len=%d  hdr[0x04]=%#x hdr[0x08]=%d hdr[0x0c]=%#x hdr[0x10]=%d hdr[0x14]=%d hdr[0x18]=%d'
              % (path.name, len(data), head[1], head[2], head[3], head[4], head[5], head[6]))
        print('   declared length hdr[0x14] %s actual file length (len - hdr[0x14] = %d)'
              % ('==' if head[5] == len(data) else '!=', len(data) - head[5]))
        cursor = 64 + head[4] * 256
        for i, (name, size, off, mode) in enumerate(records):
            payload = data[off:off + size]
            print('   [%2d] off=%8d size=%8d mode=%#x contig=%s %s'
                  % (i, off, size, mode, off == cursor, name))
            is_exe = payload.startswith(b'#!') or (payload.startswith(b'\x7fELF') and not name.endswith('.ko'))
            put(safe(rootfs, name), payload, 0o755 if is_exe else 0o644)
            cursor += size
        trailer = data[cursor:]
        print('   trailer %d bytes at %d: %s' % (len(trailer), cursor, trailer[:8].hex() + '...' + trailer[-4:].hex()))
        print('   trailer ok=%s  end-of-data + 64 == file length: %s'
              % (trailer[:4] == trailer[-4:] == struct.pack('<I', MAGIC), cursor + 64 == len(data)))
    # inner application archives, staged for inspection
    for arcname, directory in [('usr/device_service.tgz', 'myapp'), ('usr/ix3000.tar', 'myapp'), ('web/en.tar', 'web')]:
        with tarfile.open(rootfs / arcname, mode='r:gz') as arc:
            n = 0
            for m in arc:
                dest = safe(rootfs / directory, m.name)
                if m.isdir():
                    dest.mkdir(parents=True, exist_ok=True)
                elif m.isfile() or m.islnk() or m.issym():
                    if m.isfile():
                        put(dest, arc.extractfile(m).read(), m.mode)
                    n += 1
                else:
                    raise ValueError(m.name)
        print('staged %s -> %s (%d members)' % (arcname, directory, n))
    u = (rootfs / 'tmp/uImage_orig12').read_bytes()
    magic, hcrc, ts, size, load, entry, dcrc = struct.unpack_from('>7I', u)
    print('uImage magic=%#x size=%d load=%#x entry=%#x hdrcrc_ok=%s dcrc_ok=%s'
          % (magic, size, load, entry, zlib.crc32(u[:4] + bytes(4) + u[8:64]) == hcrc, zlib.crc32(u[64:]) == dcrc))


if __name__ == '__main__':
    main()
