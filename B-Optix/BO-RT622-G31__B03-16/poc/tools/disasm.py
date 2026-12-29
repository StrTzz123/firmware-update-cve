#!/usr/bin/env python3
"""Disassemble selected vaddr ranges of an ELF with capstone and resolve adrp/add string refs.
usage: python3 -I disasm.py <elf> <start_va> <end_va> [...]
"""
import struct
import sys

import capstone

path = sys.argv[1]
b = open(path, "rb").read()
e_phoff = struct.unpack_from("<Q", b, 0x20)[0]
e_phentsize, e_phnum = struct.unpack_from("<HH", b, 0x36)
segs = []
for n in range(e_phnum):
    p_type, _fl, p_off, p_vaddr, _pa, p_filesz, _msz, _al = struct.unpack_from("<IIQQQQQQ", b, e_phoff + n * e_phentsize)
    if p_type == 1:
        segs.append((p_off, p_vaddr, p_filesz))


def off_of(va):
    for o, v, s in segs:
        if v <= va < v + s:
            return va - v + o
    return None


def cstr(va, maxlen=120):
    o = off_of(va)
    if o is None:
        return None
    e = b.find(b"\x00", o, o + maxlen)
    s = b[o:e if e != -1 else o + maxlen]
    if s and all(32 <= c < 127 or c in (9, 10) for c in s):
        return s.decode()
    return None


md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
md.detail = True
args = sys.argv[2:]
for i in range(0, len(args), 2):
    start, end = int(args[i], 16), int(args[i + 1], 16)
    print("---- %s 0x%x..0x%x" % (path.rsplit('/', 1)[-1], start, end))
    o = off_of(start)
    code = b[o:o + (end - start)]
    adrp = {}
    for ins in md.disasm(code, start):
        note = ""
        m = ins.mnemonic
        if m == "adrp":
            adrp[ins.operands[0].reg] = ins.operands[1].imm
        elif m == "add" and len(ins.operands) == 3 and ins.operands[2].type == capstone.arm64.ARM64_OP_IMM:
            base = adrp.get(ins.operands[1].reg)
            if base is not None:
                va = base + ins.operands[2].imm
                s = cstr(va)
                note = "   ; 0x%x %r" % (va, s) if s is not None else "   ; =0x%x" % va
                if ins.operands[0].reg == ins.operands[1].reg:
                    adrp[ins.operands[0].reg] = va
        elif m == "ldr" and len(ins.operands) == 2 and ins.operands[1].type == capstone.arm64.ARM64_OP_MEM:
            base = adrp.get(ins.operands[1].mem.base)
            if base is not None:
                va = base + ins.operands[1].mem.disp
                oo = off_of(va)
                if oo is not None:
                    q = struct.unpack_from("<Q", b, oo)[0]
                    s = cstr(q)
                    note = "   ; [0x%x] = 0x%x %r" % (va, q, s)
                    adrp[ins.operands[0].reg] = q
        elif m in ("bl", "b") and ins.operands[0].type == capstone.arm64.ARM64_OP_IMM:
            t = ins.operands[0].imm
            s = cstr(t)
            if s is not None:
                note = "   ; -> 0x%x %r" % (t, s)
        print("0x%08x  %-8s %s%s" % (ins.address, m, ins.op_str, note))
