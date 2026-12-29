#!/usr/bin/env python3
"""B09-02 helper: annotated ARM disassembly of a vaddr range of a stripped vendor ELF (capstone).

usage: python3 -I annot.py <elf> <start_vaddr> <end_vaddr>

Prints one line per instruction (`vaddr: mnemonic operands`) and adds
  `; = "text"`  for `ldr rX,[pc,#imm]` whose literal word is the address of a printable C string,
  `<name@plt>` for ARM `bl` targets inside the PLT (stub i = .plt + 20 + 12*i, order of .rel.plt).
Virtual address = file offset + 0x8000 for /bin/brmd5 and /bin/server of this firmware.
"""
import re
import struct
import sys

import capstone
from capstone import arm

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
b = open(path, "rb").read()
phoff, phentsize, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 42)[0], struct.unpack_from("<H", b, 44)[0]
loads = [struct.unpack_from("<8I", b, phoff + i * phentsize) for i in range(phnum)]
loads = [(p[2], p[1], p[4]) for p in loads if p[0] == 1]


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
    raw = b[o:o + 100].split(b"\0")[0]
    if 2 <= len(raw) <= 96 and all(32 <= c < 127 or c in (9, 10) for c in raw):
        return raw.decode()
    return None


# PLT names: .rel.plt entries (ELF32 Rel) in order, matched against .dynsym via .dynstr
shoff = struct.unpack_from("<I", b, 0x20)[0]
shentsize, shnum, shstrndx = struct.unpack_from("<3H", b, 0x2E)
secs = [struct.unpack_from("<10I", b, shoff + i * shentsize) for i in range(shnum)]
shname = secs[shstrndx]
def sname(s):
    return b[shname[4] + s[0]:].split(b"\0")[0].decode()
plt = [s for s in secs if sname(s) == ".plt"][0]
dynsym = [s for s in secs if sname(s) == ".dynsym"][0]
dynstr = [s for s in secs if sname(s) == ".dynstr"][0]
symname = lambda i: b[dynstr[4] + struct.unpack_from("<I", b, dynsym[4] + 16 * i)[0]:].split(b"\0")[0].decode()
plt_names = {}
for s in secs:
    if s[1] == 9 and sname(s) == ".rel.plt":          # SHT_REL (ELF32 ARM)
        for i in range(s[5] // 8):
            r_info = struct.unpack_from("<I", b, s[4] + 8 * i + 4)[0]
            plt_names[plt[3] + 20 + 12 * i] = symname(r_info >> 8)

md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
md.detail = True
lo = {}                                            # register -> (low half, instruction index) of the last movw
for idx, ins in enumerate(md.disasm(b[off(start):off(end)], start)):
    note = ""
    m = re.match(r"(\w+), #(0x[0-9a-f]+|\d+)$", ins.op_str)
    if ins.mnemonic == "movw" and m:
        lo[m.group(1)] = (int(m.group(2), 0), idx)
    elif ins.mnemonic == "movt" and m and m.group(1) in lo and idx - lo[m.group(1)][1] <= 6:
        t = ((int(m.group(2), 0) & 0xFFFF) << 16) | lo[m.group(1)][0]
        s_ = cstr(t)
        if s_ is not None:
            note = f"   ; r{m.group(1)[1:]} = 0x{t:x} -> {s_!r}"
    if ins.id == arm.ARM_INS_LDR and len(ins.operands) == 2 and ins.operands[1].type == arm.ARM_OP_MEM \
            and ins.operands[1].mem.base == arm.ARM_REG_PC:
        lit = ((ins.address + 8) & ~3) + ins.operands[1].mem.disp
        w = word(lit)
        s = cstr(w) if w is not None else None
        if s is not None:
            note = "   ; = " + repr(s) + f"   (string @ 0x{w:x})"
    if ins.id in (arm.ARM_INS_BL, arm.ARM_INS_B) and ins.operands and ins.operands[0].type == arm.ARM_OP_IMM:
        t = ins.operands[0].imm
        if t in plt_names:
            note += f"   <{plt_names[t]}@plt>"
    print(f"{ins.address:6x}:  {ins.mnemonic:<8} {ins.op_str}{note}")
