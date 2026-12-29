#!/usr/bin/env python3
"""Tiny aarch64 ELF disassembly helper (pyelftools + capstone).

usage: dis.py <elf> cmd [args]
  str  <regex>                 list .rodata-ish strings matching regex: vaddr, file off, text
  refs <vaddr_hex>             find adrp/add pairs that materialise a vaddr (code xrefs)
  fn   <vaddr_hex> [len]       disassemble a function (stops at first `ret` unless len given)
  dis  <vaddr_hex> <len>       disassemble exactly len bytes
  off  <vaddr_hex>             vaddr -> file offset and section
"""
import re
import sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile

path = sys.argv[1]
cmd = sys.argv[2]
f = open(path, "rb")
elf = ELFFile(f)
data = open(path, "rb").read()
segs = []
for seg in elf.iter_segments():
    if seg["p_type"] == "PT_LOAD":
        segs.append((seg["p_vaddr"], seg["p_filesz"], seg["p_offset"], seg["p_flags"]))
secs = []
for s in elf.iter_sections():
    if s["sh_flags"] & 0x2 and s["sh_type"] != "SHT_NOBITS":
        secs.append((s["sh_addr"], s["sh_size"], s["sh_offset"], s.name))


def v2o(v):
    for va, sz, off, fl in segs:
        if va <= v < va + sz:
            return off + (v - va)
    return None


def sec_of(v):
    for va, sz, off, name in secs:
        if va <= v < va + sz:
            return name
    return "?"


def cstr(v, maxlen=200):
    o = v2o(v)
    if o is None:
        return None
    e = data.find(b"\0", o, o + maxlen)
    if e < 0:
        return None
    b = data[o:e]
    if len(b) == 0:
        return ""
    try:
        t = b.decode("ascii")
    except UnicodeDecodeError:
        return None
    if all(32 <= ord(c) < 127 or c in "\n\r\t" for c in t):
        return t
    return None


md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
md.detail = True

if cmd == "off":
    v = int(sys.argv[3], 16)
    print("vaddr 0x%x -> file off 0x%x section %s" % (v, v2o(v), sec_of(v)))
elif cmd == "str":
    rx = re.compile(sys.argv[3].encode(), re.I)
    for va, sz, off, name in secs:
        if name not in (".rodata", ".data", ".data.rel.ro"):
            continue
        blob = data[off:off + sz]
        for m in re.finditer(rb"[\x20-\x7e\t\r\n]{3,}", blob):
            if rx.search(m.group(0)):
                print("0x%06x (file 0x%06x %s) %s" % (va + m.start(), off + m.start(), name,
                                                     m.group(0).decode("ascii").replace("\n", "\\n")[:200]))
elif cmd == "refs":
    target = int(sys.argv[3], 16)
    # scan all executable sections for adrp followed (within the same basic block) by add xN, xN, #imm
    md.skipdata = True
    if not secs:
        secs = [(s["sh_addr"], s["sh_size"], s["sh_offset"], s.name) for s in elf.iter_sections() if s["sh_flags"] & 0x4 and s["sh_type"] != "SHT_NOBITS"]
        print("sections (X):", [(hex(a), hex(z), n) for a, z, o, n in secs])
    for va, sz, off, name in secs:
        if not (name == ".text" or sz > 0x10000):
            continue
        code = data[off:off + sz]
        regs = {}
        prev = None
        for i in md.disasm(code, va):
            ops = i.op_str.replace(" ", "").split(",")
            if i.mnemonic == "adrp":
                imm = int(i.op_str.split("#")[1], 16) if "#" in i.op_str else None
                try:
                    imm = int(i.op_str.split("#")[1].split(",")[0], 16)
                except Exception:
                    imm = None
                regs[ops[0]] = imm
                regsl = list(regs.items())
                for r, page in regsl:
                    if page == target & ~0xFFF:
                        pass
            elif i.mnemonic == "add" and len(ops) == 3 and ops[1] in regs and ops[2].startswith("#"):
                try:
                    imm = int(ops[2][1:], 16)
                except Exception:
                    continue
                addr = regs[ops[1]] + imm
                if addr == target:
                    s = cstr(addr)
                    print("xref 0x%x (%s): materialises 0x%x %r  [prev: %s %s]" % (i.address, name, addr, s, prev[0], prev[1]))
            if i.mnemonic in ("b", "br", "ret", "cbz", "cbnz") or i.mnemonic.startswith("b.") or i.mnemonic.startswith("tb"):
                regs.clear()
                regs.clear()
            prev = (i.mnemonic, i.op_str)
elif cmd in ("fn", "dis"):
    start = int(sys.argv[3], 16)
    if cmd == "dis":
        n = int(sys.argv[4], 0)
        code = data[v2o(start):v2o(start) + n]
        end = start + n
    else:
        n = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0x600
        code = data[v2o(start):v2o(start) + n]
        end = start + n
    last_adrp = {}
    md.skipdata = True
    for i in md.disasm(code, start):
        note = ""
        ops = i.op_str.replace(" ", "").split(",")
        if i.mnemonic == "adrp":
            try:
                last_adrp[ops[0]] = int(ops[1][1:], 16)
            except Exception:
                pass
        elif i.mnemonic == "add" and len(ops) == 3 and ops[1] in last_adrp and ops[2].startswith("#"):
            try:
                addr = last_adrp[ops[1]] + int(ops[2][1:], 16)
            except Exception:
                addr = None
            if addr is not None:
                s = cstr(addr)
                if s is not None:
                    note = "   ; 0x%x %r" % (addr, s[:120])
                else:
                    note = "   ; 0x%x" % addr
        elif i.mnemonic == "ldr" and "[" in i.op_str:
            m = re.search(r"\[(x\d+), #?(0x[0-9a-f]+|\d+)?\]", i.op_str.replace(" ", ""))
            if m and m.group(1) in last_adrp:
                imm = int(m.group(2), 16) if m.group(2) and m.group(2).startswith("0x") else (int(m.group(2)) if m.group(2) else 0)
                addr = last_adrp[m.group(1)] + imm
                o = v2o(addr)
                if o is not None:
                    ptr = int.from_bytes(data[o:o + 8], "little")
                    s = cstr(ptr)
                    note = "   ; [0x%x] = 0x%x %s" % (addr, ptr, repr(s[:80]) if s is not None else "")
        print("%08x  %-8s %s%s" % (i.address, i.mnemonic, i.op_str, note))
        if cmd == "fn" and i.mnemonic == "ret":
            # stop only at the last ret of a small window: keep going if more code follows immediately
            pass
elif cmd == "ptr":
    # dump pointers from a table: ptr <vaddr> <count>
    v = int(sys.argv[3], 16)
    cnt = int(sys.argv[4], 0)
    o = v2o(v)
    for k in range(cnt):
        b = data[o + 8 * k:o + 8 * k + 8]
        p = int.from_bytes(b, "little")
        print("0x%x: 0x%016x %s" % (v + 8 * k, p, repr(cstr(p)) if cstr(p) is not None else ""))
