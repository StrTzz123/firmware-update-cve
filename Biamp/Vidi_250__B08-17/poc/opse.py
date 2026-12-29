#!/usr/bin/env python3
"""B08-17 Biamp Vidi 250 — OPSE container helper (key-less additive checksum only).

Container (all multi-byte fields little-endian unless noted):
  0x00  "OPSE"                      magic (memcmp in CheckUpgradeHead 0xfd6a0)
  0x04  u8  swver_major (0x64 = 100 -> img_swver/100 compared to device softPartVer)
  0x08  char model[32]              "KU19080"
  0x28  u16 type (1 = full firmware flash)
  0x2a  u16 num  (number of sub-images)
  0x30  num x { u32 idx; u32 size; char name[40]; u8 data[size]; u32 checksum }
Checksum (UpgradeStart helper 0x199b50, verified by 0x199bc8):
  little-endian 16-bit word sum with one's-complement folding, final value inverted (~sum).
usage:
  opse.py verify <vendor.bin>                 recompute every sub-image checksum
  opse.py build <out.bin> <name> <file> [...]  forge a container from arbitrary files
"""
import struct, sys


def ks_checksum(data: bytes) -> int:
    s = 0
    i = 0
    n = len(data)
    while n > 1:
        s += (data[i + 1] << 8) | data[i]
        i += 2
        n -= 2
    if n > 0:
        s += data[i]
    while s >> 16:
        s = (s & 0xffff) + (s >> 16)
    return (~s) & 0xffffffff


def parse(blob: bytes):
    assert blob[:4] == b'OPSE', 'bad magic'
    hdr = dict(magic=blob[:4], swver=blob[4], model=blob[8:40].split(b'\0')[0],
               type=struct.unpack_from('<H', blob, 0x28)[0], num=struct.unpack_from('<H', blob, 0x2a)[0])
    parts = []
    pos = 0x30
    for _ in range(hdr['num']):
        idx, size = struct.unpack_from('<II', blob, pos)
        name = blob[pos + 8:pos + 48].split(b'\0')[0].decode()
        data = blob[pos + 48:pos + 48 + size]
        stored = struct.unpack_from('<I', blob, pos + 48 + size)[0]
        parts.append((idx, name, data, stored, pos))
        pos += 48 + size + 4
    return hdr, parts


def build(model: bytes, items, swver=0x64, typ=1) -> bytes:
    out = bytearray(0x30)
    out[0:4] = b'OPSE'
    out[4] = swver
    out[8:8 + len(model)] = model
    struct.pack_into('<HH', out, 0x28, typ, len(items))
    for idx, (name, data) in enumerate(items):
        nb = name.encode().ljust(40, b'\0')
        out += struct.pack('<II', idx, len(data)) + nb + data + struct.pack('<I', ks_checksum(data))
    return bytes(out)


def main():
    if sys.argv[1] == 'verify':
        blob = open(sys.argv[2], 'rb').read()
        hdr, parts = parse(blob)
        print(f"file={sys.argv[2]} len={len(blob)} magic={hdr['magic']} swver={hdr['swver']} "
              f"model={hdr['model']} type={hdr['type']} num={hdr['num']}")
        for idx, name, data, stored, pos in parts:
            calc = ks_checksum(data)
            print(f"  [{idx}] {name:10s} hdr@0x{pos:06x} size={len(data):8d} stored=0x{stored:08x} "
                  f"computed=0x{calc:08x} {'MATCH' if calc == stored else 'MISMATCH'}")
    elif sys.argv[1] == 'build':
        out = sys.argv[2]
        items = []
        args = sys.argv[3:]
        for i in range(0, len(args), 2):
            items.append((args[i], open(args[i + 1], 'rb').read()))
        blob = build(b'KU19080', items)
        open(out, 'wb').write(blob)
        print(f'wrote {out} ({len(blob)} bytes, {len(items)} sub-image(s))')


if __name__ == '__main__':
    main()
