#!/usr/bin/env python3
"""aarch64 (ELF64 LE) string xref helper for B09-29 evidence checks.

usage: a64xref.py <elf> <cmd> [args...]
   str  <hexoff> [<hexoff>...]      print C strings starting at the given FILE offsets
   xref <hexoff> [<before> [<after>]]  find ADRP+ADD references to the string at FILE offset and
                                       print the surrounding instructions (default 25/15)
   dis  <hexvaddr> <n>              linear disassembly of n instructions at a virtual address
"""
import struct, sys
from pathlib import Path
import capstone

path, cmd = Path(sys.argv[1]), sys.argv[2]
data = path.read_bytes()
e_phoff, e_phentsize, e_phnum = struct.unpack_from("<Q", data, 0x20)[0], struct.unpack_from("<H", data, 0x36)[0], struct.unpack_from("<H", data, 0x38)[0]
loads = []
for i in range(e_phnum):
    p_type, p_flags, p_off, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = struct.unpack_from("<IIQQQQQQ", data, e_phoff + i * e_phentsize)
    if p_type == 1:
        loads.append((p_off, p_vaddr, p_filesz, p_memsz))


def o2v(o):
    for off, va, fsz, msz in loads:
        if off <= o < off + fsz:
            return va + o - off
    return None


def v2o(v):
    for off, va, fsz, msz in loads:
        if va <= v < va + msz:
            return off + v - va
    return None


def cstr(o, n=160):
    end = data.find(b"\0", o)
    return data[o:min(end, o + n)].decode("latin1")


md = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
md.skipdata = True


def text_range():
    off, va, fsz, msz = loads[0]
    return off, va, fsz


def disasm_all():
    off, va, fsz = text_range()
    return list(md.disasm(data[off:off + fsz], va))


def ref_of(ins, pages):
    """return target vaddr if ins is an ADD xD,xN,#imm right after an ADRP for xN (within the tracked window)"""
    if ins.mnemonic == "add" and ins.op_str.count(", ") == 2:
        d, s, imm = ins.op_str.split(", ")
        if s in pages and imm.startswith("#"):
            try:
                return int(imm[1:], 0) + pages[s]
            except ValueError:
                return None
    if ins.mnemonic == "adrp" and ins.op_str.count(", ") == 1:
        r, imm = ins.op_str.split(", ")
        try:
            pages[r] = int(imm[1:], 0)
        except ValueError:
            pass
        return None
    if ins.mnemonic == "adr" and ins.op_str.count(", ") == 1:
        r, imm = ins.op_str.split(", ")
        try:
            return int(imm[1:], 0)
        except ValueError:
            return None
    return None


def annot(ins):
    s = f"{ins.address:#x}  {ins.mnemonic:<8} {ins.op_str}"
    return s


def build_refs():
    insns = disasm_all()
    pages, refs = {}, {}
    for idx, ins in enumerate(insns):
        t = ref_of(ins, pages)
        if t is not None:
            refs.setdefault(t, []).append(idx)
    return insns, refs


if cmd == "str":
    for a in sys.argv[3:]:
        o = int(a, 16)
        print(f"{o:#x}: {cstr(o)!r}")

elif cmd == "xref":
    insns, refs = build_refs()
    off, va, fsz = text_range()
    print(f".text file {off:#x} vaddr {va:#x} size {fsz:#x}")
    before = int(sys.argv[4], 0) if len(sys.argv) > 4 else 25
    after = int(sys.argv[5], 0) if len(sys.argv) > 5 else 15
    for a in sys.argv[3].split(","):
        o = int(a, 16)
        v = o2v(o)
        print(f"\n=== string @{o:#x} (vaddr {v:#x}): {cstr(o)!r}")
        hits = refs.get(v, [])
        if not hits:
            print("  no ADRP+ADD reference found")
        for h in hits:
            print(f"  --- xref at {insns[h].address:#x}")
            lo, hi = max(0, h - before), min(len(insns), h + after + 1)
            # re-walk to annotate string refs in the window
            pages = {}
            last_adrp = {}
            for i in range(max(0, h - 400), hi):
                ins = insns[i]
                if ins.mnemonic == "adrp":
                    r, imm = ins.op_str.split(", ")
                    try:
                        pages[r] = int(imm[1:], 0)
                    except ValueError:
                        pass
                if i < lo:
                    continue
                line = annot(ins)
                t = ref_of(ins, dict(pages))
                if t is not None:
                    fo = v2o(t)
                    if fo is not None and 0x20 <= data[fo] < 0x7f:
                        line += f"    ; {cstr(fo, 90)!r}"
                    else:
                        line += f"    ; ={t:#x}"
                if ins.mnemonic in ("bl", "b") or ins.mnemonic.startswith("b."):
                    line += "  <<"
                if i == h:
                    line = "  >>" + line
                print(line)
elif cmd == "dis":
    v, n = int(sys.argv[3], 0), int(sys.argv[4])
    o = v2o(v)
    for ins in md.disasm(data[o:o + n * 4], v):
        print(annot(ins))
else:
    print(__doc__)
