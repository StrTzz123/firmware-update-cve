#!/usr/bin/env python3
"""Tiny ARM disassembly helper for the stripped static Sofia binary (B16-11 verification).
usage:
  dis.py <elf> str <regex>                 -> list matching C strings with virtual address / file offset
  dis.py <elf> va <addr> [count]           -> disassemble `count` instrs at virtual address, annotate ldr literals
  dis.py <elf> xref <str_va>               -> find literal-pool words equal to str_va and PC-relative loads of them
"""
import re, struct, sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

path = sys.argv[1]
data = open(path, "rb").read()
elf = ELFFile(open(path, "rb"))
segs = [(s["p_vaddr"], s["p_offset"], s["p_filesz"], s["p_flags"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
entry = elf.header["e_entry"]


def va2off(va):
    for v, o, sz, fl in segs:
        if v <= va < v + sz:
            return va - v + o
    return None


def off2va(off):
    for v, o, sz, fl in segs:
        if o <= off < o + sz:
            return off - o + v
    return None


def cstr(va, maxlen=200):
    off = va2off(va)
    if off is None:
        return None
    end = data.find(b"\0", off, off + maxlen)
    if end < 0:
        return None
    b = data[off:end]
    if len(b) == 0 or any(c < 9 or (13 < c < 32) for c in b):
        return None
    return b.decode("latin1")


def dis(va, count, thumb=False):
    off = va2off(va)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
    out = []
    for ins in md.disasm(data[off:off + 4 * count], va):
        line = "0x%08x: %-8s %s" % (ins.address, ins.mnemonic, ins.op_str)
        m = re.search(r"\[pc, #(-?0x[0-9a-f]+)\]", ins.op_str)
        if m and ins.mnemonic.startswith("ldr"):
            pcv = (ins.address + 8) & ~3 if not thumb else (ins.address + 4) & ~3
            lit = pcv + int(m.group(1), 16)
            lo = va2off(lit)
            if lo is not None and lo + 4 <= len(data):
                w = struct.unpack("<I", data[lo:lo + 4])[0]
                s = cstr(w)
                extra = " ; [0x%x]=0x%08x" % (lit, w)
                if s is not None:
                    extra += " -> %r" % s
                line += extra
        out.append(line)
        if ins.mnemonic in ("pop",) and "pc" in ins.op_str:
            pass
    return out


def strings(rx):
    r = re.compile(rx.encode())
    for m in re.finditer(rb"[\x20-\x7e]{3,}\x00", data):
        s = m.group(0)[:-1]
        if r.search(s):
            va = off2va(m.start())
            print("0x%08x (file 0x%08x) %r" % (va if va is not None else 0, m.start(), s.decode("latin1")))


def xref(sva):
    w = struct.pack("<I", sva)
    for m in re.finditer(re.escape(w), data):
        lit = m.start()
        lva = off2va(lit)
        if lva is None:
            continue
        print("literal word 0x%08x (file 0x%x)" % (lva, lit))
        lo = max(0, lit - 4096) & ~3
        for p in range(lo, lit, 4):
            insn = struct.unpack("<I", data[p:p + 4])[0]
            if insn & 0x0F7F0000 == 0x051F0000:  # ldr rX,[pc,imm]
                imm = insn & 0xFFF
                pcv = off2va(p)
                if (pcv + 8 + imm) == lva:
                    print("   ARM  ldr at 0x%08x" % pcv)
            if insn & 0xF800 == 0x4800:  # thumb ldr rX,[pc,imm]
                pcv = off2va(p)
                if ((pcv + 4) & ~3) + (insn & 0xFF) * 4 == lva:
                    print("   THUMB ldr at 0x%08x" % pcv)


if sys.argv[2] == "str":
    strings(sys.argv[3])
elif sys.argv[2] == "va":
    va = int(sys.argv[3], 16)
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    print("entry=0x%x mode=%s" % (entry, "thumb" if entry & 1 else "arm"))
    print("\n".join(dis(va, n)))
elif sys.argv[2] == "vat":
    va = int(sys.argv[3], 16)
    n = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    print("\n".join(dis(va, n, thumb=True)))
elif sys.argv[2] == "xref":
    xref(int(sys.argv[3], 16))
