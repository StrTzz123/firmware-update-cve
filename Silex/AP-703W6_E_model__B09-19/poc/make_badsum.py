"""Negative control for forge_vup.py: take the forged image and corrupt ONE data byte of the
first data strip (file offset 0x59) WITHOUT re-computing the strip's 16-bit additive checksum.
The vendor parser must reject this file ("firm data is brocken") -- which shows that the sum16
is the only integrity gate that the parser enforces.
usage: python3 -I make_badsum.py <forged.bin> <badsum.bin>
"""
from pathlib import Path
import struct, sys

src, dst = Path(sys.argv[1]), Path(sys.argv[2])
data = bytearray(src.read_bytes())
op, seq, address, size = struct.unpack_from('>HHIH', data, 0x4f)
assert (op, seq, address, size) == (3, 1, 0x2a0000, 480), (op, seq, address, size)
stored = struct.unpack_from('>H', data, 0x4f + 10 + size)[0]
assert sum(data[0x59:0x59 + size]) & 0xffff == stored          # still consistent before the change
data[0x59] ^= 0x01                                             # one byte, checksum left untouched
new = sum(data[0x59:0x59 + size]) & 0xffff
assert new == (stored - 1) & 0xffff or new == (stored + 1) & 0xffff
dst.write_bytes(data)
print(f'written {dst} ({len(data)} bytes); strip 1 stored sum16=0x{stored:04x}, '
      f'recomputed after the 1-byte change=0x{new:04x}')
