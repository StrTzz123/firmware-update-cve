#!/usr/bin/env python3
"""funcstart.py <elf> <addr> : nearest preceding ARM prologue (push {...,lr}) and its size"""
import struct, sys, capstone
b = open(sys.argv[1], 'rb').read()
a = int(sys.argv[2], 16)
phoff, phentsize, phnum = struct.unpack_from('<I', b, 28)[0], struct.unpack_from('<H', b, 42)[0], struct.unpack_from('<H', b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]
def off(va):
    for v, o, s in loads:
        if v <= va < v + s: return o + va - v
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
start = a - 0x400
ins = list(md.disasm(b[off(start):off(a)], start))
cands = [i for i in range(len(ins) - 1) if ins[i].mnemonic == 'push' and ins[i].op_str.endswith(', lr}') and '{' in ins[i].op_str
          and ins[i+1].mnemonic in ('sub', 'add', 'vpush', 'stmfd') ]
for i in cands[-3:]:
    print(f'prologue {ins[i].address:x}: {ins[i].mnemonic} {ins[i].op_str} ; {ins[i+1].mnemonic} {ins[i+1].op_str}')
