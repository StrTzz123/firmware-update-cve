#!/usr/bin/env python3
"""B09-02 helper: find ARM code that references given string literals (via literal pools / PC-relative loads).

usage: python3 -I xref.py <elf> <string-substring> [<string-substring> ...]
Prints every `ldr rX, [pc, #imm]` whose literal word equals the address of a matching .rodata string.
"""
import struct
import sys

import capstone
from capstone import arm

path = sys.argv[1]
needles = [s.encode() for s in sys.argv[2:]]
b = open(path, "rb").read()
phoff, phentsize, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 42)[0], struct.unpack_from("<H", b, 44)[0]
loads = []
for i in range(phnum):
    p_type, p_offset, p_vaddr, _p, p_filesz, _m, flags, _a = struct.unpack_from("<8I", b, phoff + i * phentsize)
    if p_type == 1:
        loads.append((p_vaddr, p_offset, p_filesz, flags))


def off(va):
    for v, o, s, _f in loads:
        if v <= va < v + s:
            return o + va - v
    return None


# 1. addresses of the strings
targets = {}
for v, o, s, _f in loads:
    if s == 0:
        continue
    seg = b[o:o + s]
    for n in needles:
        i = seg.find(n)
        while i >= 0:
            if (i == 0 or seg[i - 1] == 0) and b"\0" in seg[i:i + 200]:
                targets[v + i] = n.decode()
            i = seg.find(n, i + 1)
for t in sorted(targets):
    print(f"string 0x{t:06x} (file 0x{off(t):06x}): {targets[t]!r}")
words = {}
for t in targets:
    words[t] = []
    for v, o, s, _f in loads:
        seg = b[o:o + s]
        i = seg.find(struct.pack("<I", t))
        while i >= 0:
            if i % 4 == 0:
                words[t].append(v + i)
            i = seg.find(struct.pack("<I", t), i + 1)
for t in sorted(words):
    print(f"  literal words holding 0x{t:06x}: {[hex(x) for x in words[t]]}")

# 2. instructions that load those literal words
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.detail = True
md.skipdata = True
hits = []
for v, o, s, flags in loads:
    if not flags & 1:
        continue
    for ins in md.disasm(b[o:o + s], v):
        if ins.id != arm.ARM_INS_LDR or len(ins.operands) != 2:
            continue
        op = ins.operands
        if op[1].type != arm.ARM_OP_MEM or op[1].mem.base != arm.ARM_REG_PC:
            continue
        addr = ((ins.address + 8) & ~3) + op[1].mem.disp
        for t in words:
            if addr in words[t]:
                hits.append((ins.address, targets[t], t))
for a, name, t in sorted(hits):
    print(f"xref  0x{a:06x}: ldr from literal 0x{t:06x} -> {name!r}")
