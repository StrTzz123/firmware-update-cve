#!/usr/bin/env python3
"""B03-30 Akuvox E12S MORR/TAPR container: parse / verify / restamp with Python's standard library only.

The two "checksums" of the container are what /app/bin/upgradetool checks (VA 0x4050F4 and 0x4051F4):
  header : header[0x08] == XOR of the 32-bit little-endian words header[0x0C:0x8C]
  body   : header[0x28] == XOR of the 32-bit little-endian words rom[0x8C : 0x8C + header[0x24]]
No key, no secret is involved.

Usage:
  romtool.py parse   <rom>                 # dump header fields + TAPR table, verify both XOR values
  romtool.py restamp <rom> <out>           # recompute header[0x08] and header[0x28] in place (body first!)
  romtool.py patch   <rom> <out> <offset> <hexbytes>   # patch bytes, then restamp
"""
import struct, sys

MORR = 0x52524F4D
HDR_END = 0x8C


def wxor(buf):
    v = 0
    for w in struct.unpack('<%dI' % (len(buf) // 4), buf[:len(buf) // 4 * 4]):
        v ^= w
    return v


def parse(rom):
    magic, hdr_size, hdr_sum = struct.unpack_from('<3I', rom, 0)
    rom_size, body_sum = struct.unpack_from('<2I', rom, 0x24)
    print('magic            = %08X (%s)' % (magic, rom[:4]))
    print('hdr_size  @0x04  = %#x   hdr_sum @0x08 = %08X' % (hdr_size, hdr_sum))
    print('rom_size  @0x24  = %#x (%d)   file size = %d' % (rom_size, rom_size, len(rom)))
    print('body_sum  @0x28  = %08X' % body_sum)
    c_hdr = wxor(rom[0x0C:HDR_END])
    c_body = wxor(rom[HDR_END:HDR_END + (rom_size // 4) * 4])
    print('calc hdr_sum     = %08X -> %s' % (c_hdr, 'MATCH' if c_hdr == hdr_sum else 'MISMATCH'))
    print('calc body_sum    = %08X -> %s' % (c_body, 'MATCH' if c_body == body_sum else 'MISMATCH'))
    print('TAPR table @0x8C (44 bytes per entry; fields the updater reads: +0x18 id, +0x1C key, +0x20 size, +0x28 offset):')
    off = HDR_END
    n = 0
    while rom[off:off + 4] == b'TAPR':
        w = struct.unpack_from('<11I', rom, off)
        print('  [%d] @0x%03X  id=%d key=%08X size=%#-9x offset=%#-9x (unused by updater: +0x08=%08X +0x24=%08X)' % (
            n, off, w[6], w[7], w[8], w[10], w[2], w[9]))
        n += 1
        off += 44
    print('  %d entries, first payload at 0x%X' % (n, off))
    return c_hdr == hdr_sum, c_body == body_sum


def restamp(rom):
    rom = bytearray(rom)
    rom_size = struct.unpack_from('<I', rom, 0x24)[0]
    # order matters: 0x28 (body checksum) lies inside the header checksum's range [0x0C, 0x8C)
    struct.pack_into('<I', rom, 0x28, wxor(rom[HDR_END:HDR_END + (rom_size // 4) * 4]))
    struct.pack_into('<I', rom, 0x08, wxor(rom[0x0C:HDR_END]))
    return bytes(rom)


def main():
    cmd, path = sys.argv[1], sys.argv[2]
    rom = open(path, 'rb').read()
    if cmd == 'parse':
        parse(rom)
    elif cmd == 'restamp':
        open(sys.argv[3], 'wb').write(restamp(rom))
        print('restamped ->', sys.argv[3])
    elif cmd == 'patch':
        out, off, hexbytes = sys.argv[3], int(sys.argv[4], 0), bytes.fromhex(sys.argv[5])
        rom = bytearray(rom)
        print('patch @0x%X: %s -> %s' % (off, rom[off:off + len(hexbytes)].hex(), hexbytes.hex()))
        rom[off:off + len(hexbytes)] = hexbytes
        open(out, 'wb').write(restamp(bytes(rom)))
        print('restamped ->', out)
    else:
        raise SystemExit(__doc__)


if __name__ == '__main__':
    main()
