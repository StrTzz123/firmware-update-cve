#!/usr/bin/env python3
"""annotated linear disassembly of an aarch64 ELF64-LE region (ADRP+ADD string comments, BL targets resolved to
function starts).  usage: a64ann.py <elf> <vaddr_start> <vaddr_end_inclusive>"""
import bisect, struct, sys
from pathlib import Path
import capstone

data = Path(sys.argv[1]).read_bytes()
start, end = int(sys.argv[2], 0), int(sys.argv[3], 0)
e_phoff, e_phentsize, e_phnum = struct.unpack_from("<Q", data, 0x20)[0], struct.unpack_from("<H", data, 0x36)[0], struct.unpack_from("<H", data, 0x38)[0]
loads = [struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * e_phentsize) for i in range(e_phnum)]
loads = [(p[2], p[3], p[5], p[6]) for p in loads if p[0] == 1]


def v2o(v):
    for off, va, fsz, msz in loads:
        if va <= v < va + msz:
            return off + v - va


def cstr(v, n=110):
    o = v2o(v)
    if o is None or o >= len(data) or not (0x20 <= data[o] < 0x7f):
        return None
    e = data.find(b"\0", o)
    s = data[o:min(e, o + n)]
    return s.decode("latin1") if all(0x09 <= c < 0x7f for c in s) else None


md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.skipdata = True
# function starts = targets of direct 'b'/'bl' plus stp x29,x30 prologues
fstarts = set()
for i in md.disasm(data[loads[0][0]:loads[0][0] + loads[0][2]], loads[0][1]):
    if i.mnemonic in ("bl", "b") and i.op_str.startswith("#"):
        fstarts.add(int(i.op_str[1:], 0))
    elif i.mnemonic == "stp" and i.op_str.startswith("x29, x30, [sp"):
        fstarts.add(i.address)
fs = sorted(fstarts)
pages = {}
o = v2o(start)
for i in md.disasm(data[o:o + (end - start)], start):
    line = f"{i.address:#x}  {i.mnemonic:<7} {i.op_str}"
    if i.mnemonic == "adrp":
        r, imm = i.op_str.split(", ")
        try:
            pages[r] = int(imm[1:], 0)
        except ValueError:
            pass
    elif i.mnemonic == "add" and i.op_str.count(", ") == 2 and ":" not in i.op_str:
        d, s, imm = i.op_str.split(", ")
        if s in pages and imm.startswith("#"):
            try:
                t = pages[s] + int(imm[1:], 0)
                s_ = cstr(t)
                line += f"    ; {s_!r}" if s_ else f"    ; ={t:#x}"
            except ValueError:
                pass
    elif i.mnemonic in ("bl", "b") and i.op_str.startswith("#"):
        t = int(i.op_str[1:], 0)
        k = bisect.bisect_right(fs, t) - 1
        line += f"    ; -> func {fs[k]:#x}" if k >= 0 and t - fs[k] < 0x1000 else ""
    print(line)
