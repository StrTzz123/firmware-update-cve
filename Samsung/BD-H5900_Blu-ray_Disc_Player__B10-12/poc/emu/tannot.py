#!/usr/bin/env python3
"""Annotated Thumb/ARM disassembly of a vaddr range of a stripped vendor ELF (capstone).

usage: python -I tannot.py <elf> <start_vaddr> <end_vaddr> [arm]

One line per instruction (`vaddr: bytes  mnemonic operands`) plus
  `<name@plt>`            for bl/blx/b targets inside the PLT, directly or through a long-branch
                          veneer (`bx pc` + ARM `b`, or `ldr pc,[pc,#-4]` + word),
  `; = "text" @ 0xADDR`   for pc-relative loads / `add rX, pc` that yield a C string address,
  `; = 0x...`             for any other pc-relative literal,
  `; -> sub_XXXX`         for direct calls into the binary itself.
"""
import struct
import sys

import capstone
from capstone import arm, arm_const as A

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
force_arm = len(sys.argv) > 4
b = open(path, "rb").read()
phoff, phentsize, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 42)[0], struct.unpack_from("<H", b, 44)[0]
loads = [(p[2], p[1], p[4]) for p in (struct.unpack_from("<8I", b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]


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
    raw = b[o:o + 160].split(b"\0")[0]
    if 2 <= len(raw) <= 140 and all(32 <= c < 127 or c in (9, 10) for c in raw):
        return raw.decode()
    return None


shoff = struct.unpack_from("<I", b, 0x20)[0]
shentsize, shnum, shstrndx = struct.unpack_from("<3H", b, 0x2E)
secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
shname = secs[shstrndx]
sname = lambda s: b[shname[4] + s[0]:shname[4] + s[0] + 64].split(b"\0")[0].decode()
plt = next(s for s in secs if sname(s) == ".plt")
dynsym = next(s for s in secs if sname(s) == ".dynsym")
dynstr = next(s for s in secs if sname(s) == ".dynstr")
symname = lambda i: b[dynstr[4] + struct.unpack_from("<I", b, dynsym[4] + 16 * i)[0]:][:400].split(b"\0")[0].decode()
plt_names = {}
for s in secs:
    if s[1] == 9 and sname(s) == ".rel.plt":
        for i in range(s[5] // 8):
            r_info = struct.unpack_from("<I", b, s[4] + 8 * i + 4)[0]
            plt_names[plt[3] + 20 + 12 * i] = symname(r_info >> 8)
print(f"# .plt 0x{plt[3]:x}..0x{plt[3] + plt[5]:x}, {len(plt_names)} PLT symbols; range 0x{start:x}..0x{end:x}, "
      f"{'ARM' if force_arm or start & 1 == 0 and False else 'Thumb'} mode")
start &= ~1

arm_md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
th_md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
for m in (arm_md, th_md):
    m.detail = True


def dis(md, va, n=4):
    o = off(va)
    if o is None:
        return []
    return list(md.disasm(b[o:o + n], va))


def veneer_target(va):
    """Return the final target if `va` is a long-branch veneer, else None."""
    # this binary: ARM-state long-branch veneers `ldr pc,[pc,#-4]; .word target` (reached by Thumb-2 blx)
    j = dis(arm_md, va)
    if len(j) == 1 and j[0].id == arm.ARM_INS_LDR and "[pc, #-4]" in j[0].op_str:
        return word(va + 4)
    i = dis(th_md, va)
    if len(i) == 1 and i[0].mnemonic == "bx" and i[0].op_str == "pc":
        j = dis(arm_md, va + 4)
        if len(j) == 1 and j[0].id == arm.ARM_INS_B and j[0].operands and j[0].operands[0].type == arm.ARM_OP_IMM:
            return j[0].operands[0].imm
    return None


def call_name(t):
    if t in plt_names:
        return f"<{plt_names[t]}@plt>"
    v = veneer_target(t)
    if v is not None and v in plt_names:
        return f"<veneer 0x{t:x} -> {plt_names[v]}@plt>"
    return None


md = arm_md if force_arm else th_md
md.skipdata = True
code = list(md.disasm(b[off(start):off(end)], start))
for ins in code:
    note = ""
    if ins.id == 0:                      # skipdata placeholder (.word literal pools)
        print(f"{ins.address:6x}: {ins.bytes.hex():<8} .word    0x{int.from_bytes(ins.bytes, 'little'):x}")
        continue
    ops = ins.operands
    if ins.id == arm.ARM_INS_LDR and len(ops) == 2 and ops[1].type == arm.ARM_OP_MEM and ops[1].mem.base == A.ARM_REG_PC:
        lit = ((ins.address + 4) & ~3) + ops[1].mem.disp if not force_arm else ((ins.address + 8) & ~3) + ops[1].mem.disp
        v = word(lit)
        s_ = cstr(v) if v is not None else None
        note = f"   ; = {s_!r} @ 0x{v:x}" if s_ is not None else (f"   ; = 0x{v:x}" if v is not None else "")
    elif ins.id == arm.ARM_INS_ADD and len(ops) == 2 and ops[1].type == arm.ARM_OP_REG and ops[1].reg == A.ARM_REG_PC:
        a = (ins.address + 4) & ~3
        s_ = cstr(a)
        note = f"   ; = {s_!r} @ 0x{a:x}" if s_ is not None else f"   ; = 0x{a:x}"
    if ins.id in (arm.ARM_INS_BL, arm.ARM_INS_BLX, arm.ARM_INS_B, arm.ARM_INS_CBZ, arm.ARM_INS_CBNZ) and ops and ops[0].type == arm.ARM_OP_IMM:
        t = ops[0].imm
        n_ = call_name(t)
        if n_:
            note += "   " + n_
        elif ins.id in (arm.ARM_INS_BL, arm.ARM_INS_BLX):
            note += f"   ; -> sub_{t & ~1:x}"
    raw = ins.bytes.hex()
    print(f"{ins.address:6x}: {raw:<8} {ins.mnemonic:<8} {ins.op_str}{note}")
