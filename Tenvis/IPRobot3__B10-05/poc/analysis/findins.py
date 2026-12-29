#!/usr/bin/env python3
"""findins.py <elf> <start> <end> <substr>... : list instructions whose text contains any substring"""
import struct, sys, capstone
b = open(sys.argv[1], 'rb').read()
s, e = int(sys.argv[2], 16), int(sys.argv[3], 16)
phoff, phentsize, phnum = struct.unpack_from('<I', b, 28)[0], struct.unpack_from('<H', b, 42)[0], struct.unpack_from('<H', b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]
def off(va):
    for v, o, sz in loads:
        if v <= va < v + sz: return o + va - v
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); md.skipdata = True
for ins in md.disasm(b[off(s):off(e)], s):
    t = f'{ins.mnemonic} {ins.op_str}'
    if any(x in t for x in sys.argv[4:]):
        print(f'{ins.address:6x}:  {t}')
