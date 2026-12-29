#!/usr/bin/env python3
"""callers of given vaddrs (bl / blx imm) + stores to a struct offset. usage: xref.py <elf> <target>... [--str OFF]"""
import struct, sys
import capstone
b = open(sys.argv[1], 'rb').read()
phoff, phentsize, phnum = struct.unpack_from('<I', b, 28)[0], struct.unpack_from('<H', b, 42)[0], struct.unpack_from('<H', b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]
def off(va):
    for v, o, s in loads:
        if v <= va < v + s:
            return o + va - v
def rva(o):
    for v, oo, s in loads:
        if oo <= o < oo + s:
            return v + o - oo
targets = [int(t, 16) for t in sys.argv[2:] if not t.startswith('--')]
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM); md.detail = True; md.skipdata = True
from capstone import arm
# executable segment = lowest vaddr LOAD with p_flags & 1
ex = min((p for p in (struct.unpack_from('<8I', b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1 and p[6] & 1), key=lambda p: p[2])
code = b[ex[1]:ex[1] + ex[4]]  # offset, filesz
tset = set(targets)
for ins in md.disasm(code, ex[2]):
    if ins.mnemonic in ('bl', 'blx', 'b') and ins.op_str.startswith('#'):
        t = int(ins.op_str[1:], 16)
        if t in tset:
            print(f'{ins.address:6x}: {ins.mnemonic:4} -> 0x{t:x}   [file 0x{off(ins.address):x}]')
    # stores to [rX, #0x2a8..0x2ab]
    if ins.mnemonic in ('str', 'strh', 'strb') and ']' in ins.op_str:
        for m in ('#0x2a8', '#0x2aa', '#0x2ab'):
            if m in ins.op_str:
                print(f'{ins.address:6x}: {ins.mnemonic:8} {ins.op_str}')
