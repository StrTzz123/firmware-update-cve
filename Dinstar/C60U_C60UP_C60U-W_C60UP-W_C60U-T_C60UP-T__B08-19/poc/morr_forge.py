#!/usr/bin/env python3
"""Dinstar MORR/TAPR ROM container tool (B08-19, Dinstar C60U series 2.60.11.13.4).

Container layout (verified against the real ROM and against what the vendor upgrader logs):
  0x000  MORR header, 0x80 bytes   +0x04 header_size, +0x14 partition_num, +0x24 rom_size
  0x08C  TAPR table, 0x2C bytes per partition, then the partition payloads
         TAPR+0x00 magic "TAPR"  +0x18 partition_id  +0x20 size  +0x24 data checksum  +0x28 data offset
The only integrity values the updater verifies are keyless XOR-32 sums:
  * XOR of the 11 little-endian words of a TAPR entry == "TAPR"^0x20 (0x52504174)
  * XOR of the LE words of a partition payload == TAPR+0x24  (padding with 0 for odd lengths)

usage:
  morr_forge.py info <rom>
  morr_forge.py patch <rom> <out> --offset <hex> --hex <bytes> [--no-fix]
                     [--fix-header]      # recompute TAPR/ROM checksums after the patch
"""
import os, sys
_SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path = [p for p in sys.path if os.path.abspath(p or '.') != _SCRIPT_DIR]
import argparse
import functools
import struct
import zlib


def xor32(b):
    b = b + b'\0' * (-len(b) % 4)
    v = 0
    for (w,) in struct.iter_unpack('<I', b):
        v ^= w
    return v & 0xFFFFFFFF


def parse(d):
    assert d[:4] == b'MORR', 'not a MORR image'
    hsize = struct.unpack_from('<I', d, 4)[0]
    off, parts = 0x8c, []
    while d[off:off + 4] == b'TAPR':
        f = struct.unpack_from('<11I', d, off)
        parts.append(dict(tapr=off, id=f[6], size=f[8], cks=f[9], offset=f[10]))
        off += 0x2c
    return hsize, parts


def cmd_info(a):
    d = open(a.rom, 'rb').read()
    hsize, parts = parse(d)
    print('file %s: %d bytes, header_size=%#x, partition_num=%#x, rom_size=%#x'
          % (a.rom, len(d), hsize, struct.unpack_from('<I', d, 0x14)[0], struct.unpack_from('<I', d, 0x24)[0]))
    print('header[0x08] (rom_header_checksum field) = %#010x, header[0x28] (rom_checksum field) = %#010x'
          % (struct.unpack_from('<I', d, 8)[0], struct.unpack_from('<I', d, 0x28)[0]))
    for p in parts:
        data = d[p['offset']:p['offset'] + p['size']]
        print('TAPR@%#05x id=%-3d size=%#-9x data@%#-9x stored=%#010x xor32(data)=%#010x %s'
              ' | xor of 11 TAPR words=%#010x'
              % (p['tapr'], p['id'], p['size'], p['offset'], p['cks'], xor32(data),
                 'OK' if xor32(data) == p['cks'] else 'MISMATCH', xor32(d[p['tapr']:p['tapr'] + 0x2c])))
    print('header[0x28] (rom_checksum field) = %#010x ; xor of stored TAPR checksums = %#010x'
          % (struct.unpack_from('<I', d, 0x28)[0], functools.reduce(lambda x, y: x ^ y, [p['cks'] for p in parts])))


def cmd_patch(a):
    d = bytearray(open(a.rom, 'rb').read())
    hsize, parts = parse(d)
    new = bytes.fromhex(a.hex)
    old = bytes(d[a.offset:a.offset + len(new)])
    d[a.offset:a.offset + len(new)] = new
    print('patched %#x: %s -> %s' % (a.offset, old.hex(), new.hex()))
    hit = [p for p in parts if p['offset'] <= a.offset < p['offset'] + p['size']]
    assert hit, 'offset is outside every partition payload'
    p = hit[0]
    data = bytes(d[p['offset']:p['offset'] + p['size']])
    calc = xor32(data)
    if a.no_fix:
        print('TAPR@%#x checksum left at %#010x (recomputed value would be %#010x) -> image is inconsistent'
              % (p['tapr'], p['cks'], calc))
    else:
        old_cks = p['cks']
        delta = old_cks ^ calc
        struct.pack_into('<I', d, p['tapr'] + 0x24, calc)
        print('TAPR@%#x +0x24: %#010x -> %#010x (xor32 of the %d payload bytes)' % (p['tapr'], old_cks, calc, p['size']))
        if a.fix_header:
            th_old = struct.unpack_from('<I', d, p['tapr'] + 0x08)[0]
            rh_old = struct.unpack_from('<I', d, 0x28)[0]
            struct.pack_into('<I', d, p['tapr'] + 0x08, th_old ^ delta)
            struct.pack_into('<I', d, 0x28, rh_old ^ delta)
            print('TAPR@%#x +0x08: %#010x -> %#010x ; header[0x28]: %#010x -> %#010x'
                  % (p['tapr'], th_old, th_old ^ delta, rh_old, rh_old ^ delta))
        for q in parse(bytes(d))[1]:
            dd = bytes(d[q['offset']:q['offset'] + q['size']])
            th_xor = xor32(bytes(d[q['tapr']:q['tapr'] + 0x2c]))
            print('  partition id=%-3d stored=%#010x xor32(data)=%#010x %s | tapr_xor=%#010x %s'
                  % (q['id'], q['cks'], xor32(dd), 'OK' if xor32(dd) == q['cks'] else 'MISMATCH',
                     th_xor, 'OK' if th_xor == 0x52504174 else 'STALE'))
    open(a.out, 'wb').write(d)
    print('wrote %s (%d bytes), sha256 %s' % (a.out, len(d), __import__('hashlib').sha256(d).hexdigest()))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('info'); p.add_argument('rom'); p.set_defaults(fn=cmd_info)
    p = sub.add_parser('patch'); p.add_argument('rom'); p.add_argument('out')
    p.add_argument('--offset', required=True, type=lambda s: int(s, 0))
    p.add_argument('--hex', required=True)
    p.add_argument('--no-fix', action='store_true'); p.add_argument('--fix-header', action='store_true')
    p.set_defaults(fn=cmd_patch)
    a = ap.parse_args()
    a.fn(a)


if __name__ == '__main__':
    main()
