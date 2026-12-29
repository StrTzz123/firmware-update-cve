#!/usr/bin/env python3
"""Annotated ARM disassembly of a vaddr range of a stripped vendor ELF (capstone).

usage: python3 -I annot.py <elf> <start_vaddr> <end_vaddr>

One line per instruction (`vaddr:  mnemonic operands`) plus
  `; = "text" @ 0xADDR`   for `ldr rX,[pc,#imm]` whose literal is a C string address
                          (direct, or GOT-relative and then added to the register that
                          holds the GOT base, as in main() of /mnt/mtd/ipc/upgrade),
  `<name@plt>`            for `bl`/`b` targets inside the PLT (stub i = .plt + 20 + 12*i),
  `; literal: 0x...`      for any other pc-relative load.
"""
import re
import struct
import sys

import capstone
from capstone import arm

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
b = open(path, "rb").read()
phoff, phentsize, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 42)[0], struct.unpack_from("<H", b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from("<8I", b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]   # (p_vaddr, p_offset, p_filesz)


def off(va):
    for v, o, s in loads:
        if v <= va < v + s:
            return o + va - v
    return None


def word(va):
    o = off(va)
    return struct.unpack_from("<I", b, o)[0] if o is not None and o % 4 == 0 else None


def cstr(va):
    o = off(va)
    if o is None:
        return None
    raw = b[o:o + 120].split(b"\0")[0]
    if 2 <= len(raw) <= 100 and all(32 <= c < 127 or c in (9, 10) for c in raw):
        return raw.decode()
    return None


shoff = struct.unpack_from("<I", b, 0x20)[0]
shentsize, shnum, shstrndx = struct.unpack_from("<3H", b, 0x2E)
secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
shname = secs[shstrndx]
sname = lambda s: b[shname[4] + s[0]:].split(b"\0")[0].decode()
plt = next(s for s in secs if sname(s) == ".plt")
dynsym = next(s for s in secs if sname(s) == ".dynsym")
dynstr = next(s for s in secs if sname(s) == ".dynstr")
symname = lambda i: b[dynstr[4] + struct.unpack_from("<I", b, dynsym[4] + 16 * i)[0]:].split(b"\0")[0].decode()
plt_names = {}
for s in secs:
    if s[1] == 9 and sname(s) == ".rel.plt":
        for i in range(s[5] // 8):
            r_info = struct.unpack_from("<I", b, s[4] + 8 * i + 4)[0]
            plt_names[plt[3] + 20 + 12 * i] = symname(r_info >> 8)

md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.detail = True; md.skipdata = True
code = list(md.disasm(b[off(start):off(end)], start))

# GOT base held in a register: `ldr rG,[pc,#imm]` ... `add rG, pc, rG`
got = {}
for i, ins in enumerate(code):
    if ins.mnemonic == "add" and ins.op_str.count(",") == 2:
        d, s, o = (x.strip() for x in ins.op_str.split(","))
        if s == "pc" and o == d:          # add rG, pc, rG  (Rd, Rn=pc, Rm)
            for prev in code[max(0, i - 6):i]:
                m = re.match(r"(\w+), \[pc, #(0x[0-9a-f]+|\d+)\]$", prev.op_str)
                if m and m.group(1) == d:
                    v = word(((prev.address + 8) & ~3) + int(m.group(2), 0))
                    if v is not None:
                        got[d] = ((ins.address + 8) + v) & 0xFFFFFFFF
                    break

for i, ins in enumerate(code):
    note = ""
    if ins.id == arm.ARM_INS_LDR and len(ins.operands) == 2 and ins.operands[1].type == arm.ARM_OP_MEM \
            and ins.operands[1].mem.base == arm.ARM_REG_PC:
        lit = ((ins.address + 8) & ~3) + ins.operands[1].mem.disp
        v = word(lit)
        dst = ins.op_str.split(",")[0].strip()
        cands = []
        if v is not None:
            cands.append(v)
            for nxt in code[i + 1:i + 6]:
                if nxt.mnemonic == "add" and nxt.op_str.count(",") == 2:
                    d, s, o = (x.strip() for x in nxt.op_str.split(","))
                    if s == dst and o in got:
                        cands.append((v + got[o]) & 0xFFFFFFFF)
                    elif o == dst and s in got:
                        cands.append((v + got[s]) & 0xFFFFFFFF)
        shown = False
        for a in cands:
            s_ = cstr(a)
            if s_ is not None and not (start <= a < end):
                note = f"   ; = {s_!r} @ 0x{a:x}"
                shown = True
                break
        if not shown and v is not None:
            note = f"   ; literal: 0x{v:x}"
    if ins.id in (arm.ARM_INS_BL, arm.ARM_INS_B, arm.ARM_INS_BLX) and ins.operands and ins.operands[0].type == arm.ARM_OP_IMM:
        t = ins.operands[0].imm
        if t in plt_names:
            note += f"   <{plt_names[t]}@plt>"
    print(f"{ins.address:6x}:  {ins.mnemonic:<8} {ins.op_str}{note}")
