#!/usr/bin/env python3
"""words.py <elf> <vaddr> <count> : hex words"""
import struct, sys
b = open(sys.argv[1], 'rb').read()
phoff, phentsize, phnum = struct.unpack_from('<I', b, 28)[0], struct.unpack_from('<H', b, 42)[0], struct.unpack_from('<H', b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]
def off(va):
    for v, o, s in loads:
        if v <= va < v + s: return o + va - v
va, n = int(sys.argv[2], 16), int(sys.argv[3])
o = off(va)
if o is None: print('not in file (bss)'); sys.exit()
for i in range(n):
    a = va + 4 * i
    w = struct.unpack_from('<I', b, o + 4 * i)[0]
    oo = off(w); s = ''
    if oo is not None and 0x74000 <= w < 0x85d2c:
        s = repr(b[oo:oo+24].split(b'\0')[0])
    print(f'  [0x{a:x}] = 0x{w:08x} {s}')
