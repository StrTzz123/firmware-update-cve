#!/usr/bin/env python3
"""Annotated MIPS32 BE listing of selected functions in ISS.exe (B16-27).

Resolves the PIC references the vendor binary uses so the listing is readable:
  * `lw $rN, off($gp)`  -> GOT[gp+off] value (or its .rel.dyn symbol) -> nearest name
  * `lui rX,HI` / `addiu rX,rX,LO` / `move` chains -> absolute address -> C string
  * `jal target` -> nearest .dynsym name
Usage: dis_annotate.py <ISS.exe> <start_hex> <end_hex>
"""
import bisect
import sys

from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
from elftools.elf.elffile import ELFFile


def main():
    path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    f = open(path, "rb")
    elf = ELFFile(f)
    segs = [(s["p_vaddr"], s["p_filesz"], s["p_offset"]) for s in elf.iter_segments()
            if s["p_type"] == "PT_LOAD"]

    def read(va, n):
        for v, sz, off in segs:
            if v <= va < v + sz:
                f.seek(off + va - v)
                return f.read(n)
        return b""

    def cstr(va, maxlen=100):
        b = read(va, maxlen)
        if not b:
            return None
        b = b.split(b"\0", 1)[0]
        if len(b) < 3:
            return None
        try:
            s = b.decode("ascii")
        except UnicodeDecodeError:
            return None
        if all(32 <= ord(ch) < 127 or ch in "\n\r\t" for ch in s):
            return s
        return None

    syms = []
    for secname in (".dynsym", ".symtab"):
        sec = elf.get_section_by_name(secname)
        if sec is None:
            continue
        for s in sec.iter_symbols():
            if s["st_value"] and s.name and not s.name.endswith(".c") \
                    and not s.name.endswith(".h"):
                syms.append((s["st_value"], s.name))
        if syms:
            break
    syms.sort()
    addrs = [s[0] for s in syms]

    def sym(va):
        i = bisect.bisect_right(addrs, va) - 1
        if i < 0:
            return None
        a, n = syms[i]
        return n if va == a else "%s+0x%x" % (n, va - a)

    rel = {}
    rs = elf.get_section_by_name(".rel.dyn")
    if rs is not None:
        dynsym = elf.get_section_by_name(".dynsym")
        for r in rs.iter_relocations():
            si = r["r_info_sym"]
            if si:
                rel[r["r_offset"]] = dynsym.get_symbol(si).name

    code = read(start, end - start)
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
    md.skipdata = True
    raw = list(md.disasm(code, start))
    gp = None
    for ins in raw[:6]:
        op = ins.op_str.replace(" ", "").split(",")
        if ins.mnemonic == "lui" and op[0] == "$gp":
            gp = int(op[1], 0) << 16
        elif ins.mnemonic == "addiu" and op[0] == "$gp" and gp is not None:
            gp = (gp + int(op[2], 0) + start) & 0xFFFFFFFF
            break
    print("; %s  [%#x..%#x]  $gp = %#x" % (sym(start) or hex(start), start, end, gp or 0))
    regs = {}
    pending_branch = None

    def describe(va):
        s = cstr(va)
        if s is not None:
            return "-> %r" % (s.replace("\n", "\\n").replace("\r", "\\r").replace("\t", "\\t"))
        n = sym(va)
        return ("-> %s" % n) if n else ""

    for ins in raw:
        t = "%s %s" % (ins.mnemonic, ins.op_str)
        op = ins.op_str.replace(" ", "").split(",")
        m = ins.mnemonic
        note = ""
        if m == "lui" and len(op) == 2:
            regs[op[0]] = (int(op[1], 0) << 16, "lui")
            if op[0] == "$gp":
                note = "; gp = %#x + $t9" % (int(op[1], 0) << 16)
        elif m in ("addiu", "ori", "addu") and len(op) == 3:
            src = regs.get(op[1])
            val = None
            try:
                imm = int(op[2], 0)
                if m != "ori" and imm >= 0x8000:
                    imm -= 0x10000
            except ValueError:
                imm = None
            if op[1] == "$zero" and imm is not None:
                val = imm & 0xFFFFFFFF
            elif src is not None and imm is not None and op[2] != "$zero":
                val = (src[0] + imm) & 0xFFFFFFFF
            elif m == "addu" and op[2] == "$t9":
                val = None
            if val is not None:
                regs[op[0]] = (val, "abs")
                d = describe(val) if val >= 0x400000 else ""   # small ints are constants
                if d and op[0] != "$sp":
                    note = "; %s = %#x %s" % (op[0], val, d)
                elif d:
                    note = "; %s = %#x %s" % (op[0], val, d)
            else:
                regs.pop(op[0], None)
        elif m == "move" and len(op) == 2:
            src = regs.get(op[1])
            if src is not None:
                regs[op[0]] = src
            else:
                regs.pop(op[0], None)
        elif m == "lw" and len(op) == 2 and op[1].endswith("($gp)") and gp is not None:
            try:
                off = int(op[1].split("(")[0], 0)
            except ValueError:
                off = 0
            ga = (gp + off) & 0xFFFFFFFF
            v = int.from_bytes(read(ga, 4), "big")
            if v:
                regs[op[0]] = (v, "got")
                note = "; GOT[%#x] -> %s" % (off, sym(v) or hex(v))
            else:
                regs.pop(op[0], None)
                note = "; GOT[%#x] -> (reloc) %s" % (off, rel.get(ga, "?"))
        elif m == "jalr" and len(op) == 1:
            src = regs.get(op[0])
            if src is not None:
                note = "; call %s" % (sym(src[0]) or hex(src[0]))
        elif m == "jal":
            try:
                note = "; %s" % (sym(int(op[0], 0)) or "")
            except ValueError:
                pass
        if m in ("jal", "jalr"):
            # call-clobbered registers lose their known values
            for r in ("$v0", "$a0", "$a1", "$a2", "$a3", "$t0", "$t1", "$t2", "$t3",
                      "$t4", "$t5", "$t6", "$t7", "$t8", "$t9"):
                regs.pop(r, None)
        if m == "jr" and op[0] == "$ra":
            note = (note + "  ") + "<return>"
        print("%08x:  %-8s  %-30s %s" % (ins.address, ins.bytes.hex(), t, note))


if __name__ == "__main__":
    main()
