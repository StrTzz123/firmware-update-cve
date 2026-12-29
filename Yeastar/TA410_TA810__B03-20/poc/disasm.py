#!/usr/bin/env python3
"""Annotated ARM disassembly helper (capstone + pyelftools), read-only.

usage: python3 -I disasm.py <elf> <func|0xaddr> [max_bytes]
Prints instructions of one function with symbol names for branch targets and
string / address annotations for pc-relative literal loads.
"""
import sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB

path, want = sys.argv[1], sys.argv[2]
limit = int(sys.argv[3], 0) if len(sys.argv) > 3 else 100000
f = open(path, "rb")
elf = ELFFile(f)
syms = {}
funcs = {}
for secname in (".symtab", ".dynsym"):
    sec = elf.get_section_by_name(secname)
    if not sec:
        continue
    for s in sec.iter_symbols():
        if s.name and s["st_value"]:
            syms.setdefault(s["st_value"], s.name)
            if s["st_info"]["type"] == "STT_FUNC" and s["st_size"]:
                funcs.setdefault(s.name, (s["st_value"], s["st_size"]))
if want in funcs:
    start, size = funcs[want]
else:
    start, size = int(want, 0), limit
segs = [seg for seg in elf.iter_segments() if seg["p_type"] == "PT_LOAD"]


def read(addr, n):
    for seg in segs:
        if seg["p_vaddr"] <= addr < seg["p_vaddr"] + seg["p_filesz"]:
            off = addr - seg["p_vaddr"]
            return seg.data()[off:off + n]
    return b""


def cstr(addr, maxlen=120):
    b = read(addr, maxlen)
    if not b:
        return None
    b = b.split(b"\0")[0]
    if not b or any((c < 32 or c > 126) and c not in (9, 10) for c in b):
        return None
    return b.decode()


md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
md.detail = True
code = read(start, size)
words = {}
for insn in md.disasm(code, start):
    note = ""
    if insn.mnemonic.startswith("bl") or insn.mnemonic == "b":
        try:
            tgt = int(insn.op_str.lstrip("#"), 0)
            if tgt in syms:
                note = f"  ; {syms[tgt]}"
            elif tgt in funcs.values():
                note = "  ; local"
        except ValueError:
            pass
    if insn.mnemonic.startswith("ldr") and "[pc," in insn.op_str.replace(" ", ""):
        try:
            imm = int(insn.op_str.split("#")[1].rstrip("]"), 0) if "#" in insn.op_str else 0
            lit = ((insn.address + 8) & ~3) + imm
            raw = read(lit, 4)
            val = int.from_bytes(raw, "little")
            words[insn.op_str.split(",")[0].strip()] = (val, insn.address + 8)
            note = f"  ; lit@{lit:#x}={val:#x}"
            s = cstr(val)
            if s is not None:
                note += f' "{s}"'
        except Exception as e:  # noqa: BLE001
            note = f"  ; ? {e}"
    if insn.mnemonic == "add" and insn.op_str.count(",") == 2:
        parts = [p.strip() for p in insn.op_str.split(",")]
        if parts[1] == "pc" and parts[2] in words:
            val, base = words[parts[2]]
            tgt = (val + insn.address + 8) & 0xFFFFFFFF
            s = cstr(tgt)
            note = f"  ; {parts[0]}={tgt:#x}" + (f' "{s}"' if s is not None else "")
            if tgt in syms:
                note += f" {syms[tgt]}"
    print(f"{insn.address:8x}  {insn.bytes.hex():8s}  {insn.mnemonic:8s} {insn.op_str}{note}")
