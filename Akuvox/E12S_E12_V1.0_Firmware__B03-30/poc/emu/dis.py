#!/usr/bin/env python3
"""MIPS32r2 LE disassembler helper for the stripped static binaries (VA == file offset + base).

Usage: dis.py <elf> <start_va> <end_va> [base]
Prints one instruction per line with VA + file offset and annotates lui/addiu/ori string references.
"""
import sys, struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
base = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x400000
data = open(path, 'rb').read()
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md.skipdata = True


def cstr(va):
    off = va - base
    if off < 0 or off >= len(data):
        return None
    out = b''
    while off < len(data) and len(out) < 90 and 0x20 <= data[off] < 0x7F:
        out += bytes([data[off]]); off += 1
    return out.decode() if len(out) >= 3 else None


def word(va):
    off = va - base
    return struct.unpack_from('<I', data, off)[0] if 0 <= off <= len(data) - 4 else None


regs = {}
code = data[start - base:end - base]
n = 0
for ins in md.disasm(code, start):
    n += 1
    note = ''
    ops = ins.op_str.replace(' ', '').split(',')
    if ins.mnemonic in ('lui',) and len(ops) == 2:
        regs[ops[0]] = int(ops[1], 0) << 16
    elif ins.mnemonic in ('addiu', 'ori', 'xori') and len(ops) == 3 and ops[1] in regs:
        imm = int(ops[2], 0)
        if ins.mnemonic == 'addiu':
            imm = imm - (1 << 16) if imm >= 0x8000 else imm
        va = regs[ops[1]] + imm
        s = cstr(va)
        w = word(va)
        note += ' ; %s = %#x%s' % (ops[0], va, (' "%s"' % s) if s else (' word=%#x' % w if w is not None else ''))
        regs[ops[0]] = va
    elif ins.mnemonic in ('move', 'addu') and len(ops) == 3 and ops[0] != 'sp':
        if ops[2] in regs: regs[ops[0]] = regs[ops[2]]
        elif ops[1] in regs: regs[ops[0]] = regs[ops[1]]
    elif ins.mnemonic.startswith('jal') or ins.mnemonic == 'j':
        tgt = int(ops[0], 0)
        if tgt in (0x435818,): note += ' ; strcmp'
    print('%08x  %08x  %-8s %s%s' % (ins.address, struct.unpack_from('<I', code, ins.address - start)[0], ins.mnemonic, ins.op_str, note))
    if ins.mnemonic.startswith('lw') or ins.mnemonic.startswith('sw'):
        r = ops[0] if ops[0] in regs else ops[-1].split('(')[0].rstrip(')') if '(' in ops[-1] else None
        if r in regs and ins.mnemonic.startswith('lw'): del regs[r]
print('# %d instructions' % n)
