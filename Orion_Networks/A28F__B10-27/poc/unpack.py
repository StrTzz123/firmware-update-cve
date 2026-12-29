#!/usr/bin/env python3
"""B10-27 - unpack the Orion Networks A28F upgrade package (zip -> 32-byte header + zlib payload).

usage: python3 -I unpack.py <NOS_*.zip> <work_dir>

Writes <work_dir>/package/* (zip members, verbatim) and <work_dir>/images/{NOS.bin,Bootstrap.bin,rom.bin}
(zlib-expanded images).  Uses only the Python standard library.  Read-only on the firmware file.
"""
import hashlib
import struct
import sys
import zipfile
import zlib
from pathlib import Path

MAGIC = 0xFFDCCBF2


def image_sum(data: bytes, body_len: int) -> int:
    """The vendor 'CRC': plain 32-bit additive byte sum over data[0x20 : 0x20+body_len]."""
    return sum(data[0x20:0x20 + body_len]) & 0xFFFFFFFF


def parse_header(blob: bytes):
    magic, f04, prod, f0c, ver, body_len, f18, csum = struct.unpack_from('>IIIIIIII', blob, 0)
    return dict(magic=magic, f04=f04, product=prod, f0c=f0c, version=ver, body_len=body_len,
                f18=f18, checksum=csum)


def zlib_at(blob: bytes, off: int, limit=64 * 1024 * 1024):
    dec = zlib.decompressobj()
    data = dec.decompress(blob[off:], limit)
    return data, dec.eof


def main():
    zip_path, work = Path(sys.argv[1]), Path(sys.argv[2])
    pkg = work / 'package'
    img = work / 'images'
    pkg.mkdir(parents=True, exist_ok=True)
    img.mkdir(parents=True, exist_ok=True)
    raw = zip_path.read_bytes()
    print(f'package      : {zip_path.name}  {len(raw)} bytes')
    print(f'package sha256: {hashlib.sha256(raw).hexdigest()}')
    with zipfile.ZipFile(zip_path) as z:
        for info in z.infolist():
            name = Path(info.filename).name            # flatten: never write outside work_dir
            data = z.read(info)
            (pkg / name).write_bytes(data)
            print(f'zip member   : {info.filename!r}  {len(data)} bytes  sha256 {hashlib.sha256(data).hexdigest()}')
    # zlib stream offset inside each member (NOS: 1 tag byte then zlib; Bootstrap: ROM stub then zlib)
    specs = [('NOS', 'NOS_*', 'NOS.bin', 0x21), ('Bootstrap', 'Bootstrap_*', 'Bootstrap.bin', 0x4311)]
    for label, pat, out, zoff in specs:
        src = next(pkg.glob(pat))
        blob = src.read_bytes()
        h = parse_header(blob)
        n = len(blob) - 0x20
        print(f'\n[{label}] {src.name}  {len(blob)} bytes')
        print('  header hex :', blob[:0x20].hex(' '))
        print(f'  magic=0x{h["magic"]:08X} f04=0x{h["f04"]:08X} product=0x{h["product"]:08X} '
              f'f0c=0x{h["f0c"]:08X} version=0x{h["version"]:08X}')
        print(f'  body_len(hdr[0x14])={h["body_len"]}  file_body={n}  f18=0x{h["f18"]:08X}  '
              f'checksum(hdr[0x1C])=0x{h["checksum"]:08X}')
        ok = h['magic'] == MAGIC and h['body_len'] == n
        s = image_sum(blob, h['body_len'])
        print(f'  additive sum over [0x20,0x20+{h["body_len"]}) = 0x{s:08X}  -> {"MATCH" if s == h["checksum"] else "MISMATCH"}')
        ok = ok and s == h['checksum']
        # the embedded zlib stream (fixed offset; binwalk also reports 0x21 for the NOS member)
        off = zoff
        print(f'  bytes @0x20: {blob[0x20:0x30].hex(" ")} ... {off - 0x20} body bytes before the zlib header @0x{off:X} ({blob[off:off+2].hex()})')
        data, eof = zlib_at(blob, off)
        print(f'  zlib stream @0x{off:X} eof={eof} -> {len(data)} bytes  sha256 {hashlib.sha256(data).hexdigest()}')
        (img / out).write_bytes(data)
        if label == 'Bootstrap':
            (img / 'rom.bin').write_bytes(blob[0x20:])
            print(f'  rom.bin (body without the 32-byte header): {n} bytes')
        print('  header+body consistent:', ok)
    readme = pkg.glob('README*')
    for r in readme:
        print('\n--- ' + r.name + ' ---')
        for enc in ('utf-8', 'cp1251'):
            try:
                print(r.read_bytes().decode(enc))
                break
            except UnicodeDecodeError:
                continue


if __name__ == '__main__':
    main()
