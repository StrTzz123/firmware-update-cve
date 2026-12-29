#!/usr/bin/env python3
"""Flip the first data byte of the 2nd archive member without touching its check field."""
import sys

a = bytearray(open(sys.argv[1], 'rb').read())
off = 0
for _ in range(2):
    h = a[off:off + 110]
    namesize = int(h[94:102], 16)
    name = a[off + 110:off + 110 + namesize - 1].decode()
    start = off + (110 + namesize + 3) // 4 * 4
    off = (start + int(h[54:62], 16) + 3) // 4 * 4   # next header (data is padded to 4 bytes)
print('member %s: first data byte at archive offset %d, 0x%02x -> 0xff (check field left unchanged)'
      % (name, start, a[start]))
a[start] = 0xff
open(sys.argv[2], 'wb').write(a)
