#!/usr/bin/env python3
"""Find every instruction that materialises (adrp+add within 40 bytes) or branches (bl/b) to given vaddrs.
usage: python3 -I xref_addr.py <elf> <target_va> [...]
"""
import struct, sys
import capstone
path = sys.argv[1]; targets = {int(t, 16) for t in sys.argv[2:]}
b = open(path, 'rb').read()
e_phoff = struct.unpack_from('<Q', b, 0x20)[0]
e_phentsize, e_phnum = struct.unpack_from('<HH', b, 0x36)
md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN); md.detail = True; md.skipdata = True
for n in range(e_phnum):
    t, fl, o, v, _p, fs, _m, _a = struct.unpack_from('<IIQQQQQQ', b, e_phoff + n * e_phentsize)
    if t != 1 or not (fl & 1):
        continue
    recent = {}
    for ins in md.disasm(b[o:o + fs], v):
        if ins.id == 0:
            continue
        ops = ins.operands
        try:
            if ins.mnemonic == 'adrp':
                recent[ops[0].reg] = (ins.address, ops[1].imm)
            elif ins.mnemonic == 'add' and len(ops) == 3 and ops[2].type == capstone.arm64.ARM64_OP_IMM and ops[1].reg in recent:
                a, base = recent[ops[1].reg]
                if ins.address - a <= 40:
                    va = base + ops[2].imm
                    if va in targets:
                        print('0x%08x  adrp+add -> 0x%x' % (ins.address, va))
                    recent[ops[0].reg] = (ins.address, va)
            elif ins.mnemonic in ('bl', 'b') and ops[0].type == capstone.arm64.ARM64_OP_IMM and ops[0].imm in targets:
                print('0x%08x  %-2s 0x%x' % (ins.address, ins.mnemonic, ops[0].imm))
        except capstone.CsError:
            pass
