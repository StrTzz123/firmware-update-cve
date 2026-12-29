#!/usr/bin/env python3
"""xref helper: list adrp+add (and adrp+ldr) references to rodata strings of an aarch64 ELF.
usage: python3 -I xref.py <elf> <func_start> <func_end> [substr ...]
Prints, for each reference into the read-only data segment, the target string.
"""
import struct
import sys

import capstone

path = sys.argv[1]
start, end = int(sys.argv[2], 16), int(sys.argv[3], 16)
subs = sys.argv[4:]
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


def cstr(va, maxlen=200):
    o = off_of(va)
    if o is None:
        return None
    e = b.find(b"\x00", o, o + maxlen)
    s = b[o:e if e != -1 else o + maxlen]
    if s and all(9 <= c < 127 for c in s):
        return s.decode()
    return None


md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_LITTLE_ENDIAN)
md.detail = True
md.skipdata = True
o = off_of(start)
regs = {}
last_adrp = {}
for ins in md.disasm(b[o:o + (end - start)], start):
    if ins.id == 0:
        last_adrp = {}
        continue
    ops = ins.operands
    m = ins.mnemonic
    if m == "adrp":
        last_adrp[ops[0].reg] = (ins.address, ops[1].imm)
    elif m == "add" and len(ops) == 3 and ops[2].type == capstone.arm64.ARM64_OP_IMM and ops[1].reg in last_adrp:
        if ins.address - last_adrp[ops[1].reg][0] <= 64:
            va = last_adrp[ops[1].reg][1] + ops[2].imm
            s = cstr(va)
            if s is not None and (not subs or any(x in s for x in subs)):
                print("0x%08x  %-6s %-28s -> 0x%x %r" % (ins.address, m, ins.op_str, va, s[:150]))
    elif m == "ldr" and len(ops) == 2 and ops[1].type == capstone.arm64.ARM64_OP_MEM and ops[1].mem.base in last_adrp:
        if ins.address - last_adrp[ops[1].mem.base][0] <= 32:
            va = last_adrp[ops[1].mem.base][1] + ops[1].mem.disp
            s = cstr(va)
            if s is not None and (not subs or any(x in s for x in subs)):
                print("0x%08x  %-6s %-28s -> [0x%x] %r" % (ins.address, m, ins.op_str, va, s[:150]))
    elif m in ("bl", "b", "b.eq", "b.ne", "cbz", "cbnz", "ret") or ins.address - last_adrp.get(ops[0].reg if ops else None, (0, 0))[0] > 64:
        pass
    if m in ("bl",) :
        print("0x%08x  bl     %s" % (ins.address, ins.op_str))
