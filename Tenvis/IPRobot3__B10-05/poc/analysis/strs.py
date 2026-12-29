#!/usr/bin/env python3
"""strs.py <elf> <vaddr>... : C strings / words at vaddrs ; --rel <vaddr>: REL entries targeting slot"""
import struct, sys
b = open(sys.argv[1], 'rb').read()
phoff, phentsize, phnum = struct.unpack_from('<I', b, 28)[0], struct.unpack_from('<H', b, 42)[0], struct.unpack_from('<H', b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]
def off(va):
    for v, o, s in loads:
        if v <= va < v + s: return o + va - v
def u32(va): return struct.unpack_from('<I', b, off(va))[0]
args = sys.argv[2:]
if args and args[0] == '--rel':
    # walk .dynamic for REL/RELSZ
    d = off(0x8e00c); i = 0
    while True:
        tag, val = struct.unpack_from('<II', b, d + 8 * i); i += 1
        if tag == 0: break
        if tag == 2: rel = val
        if tag == 8: relsz = val
    want = int(args[1], 16)
    for j in range(relsz // 8):
        r_off, r_info = struct.unpack_from('<II', b, off(rel) + 8 * j)
        add = u32(r_off)
        if want <= r_off < want + 0x30:
            print(f'REL slot 0x{r_off:x} type={r_info & 0xff} addend(file word)=0x{add:x}')
    sys.exit()
for a in args:
    va = int(a, 16); o = off(va)
    if o is None: print(f"0x{va:x}: not in file"); continue
    raw = b[o:o+140]
    print(f'0x{va:x} (file 0x{o:x}): {raw!r}')
