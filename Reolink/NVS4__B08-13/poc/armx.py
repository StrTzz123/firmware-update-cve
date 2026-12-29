#!/usr/bin/env python3
"""ARM/Thumb disassembly helper with literal-pool and PLT annotation (B08-13).

  armx.py <elf> range <start_hex> <end_hex>     disassemble a vaddr range
  armx.py <elf> xrefs  <sym substring> ...      find bl/branch targets of dynsym/plt symbols
  armx.py <elf> strref <hex va>                 find literal-pool references to a vaddr
  armx.py <elf> callers <hex va>                find bl targets == va
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile


class Bin:
    def __init__(self, path):
        self.f = open(path, "rb")
        self.elf = ELFFile(self.f)
        self.segs = []
        for seg in self.elf.iter_segments():
            if seg["p_type"] == "PT_LOAD":
                self.segs.append((seg["p_vaddr"], seg["p_filesz"], seg["p_offset"]))
        self.syms = {}
        for secname in (".dynsym", ".symtab"):
            sec = self.elf.get_section_by_name(secname)
            if sec:
                for s in sec.iter_symbols():
                    if s["st_value"]:
                        self.syms.setdefault(s["st_value"] & ~1, s.name)
        self.plt = {}
        for secname in (".rel.plt", ".rela.plt"):
            sec = self.elf.get_section_by_name(secname)
            if sec:
                dynsym = self.elf.get_section(sec["sh_link"])
                for i, r in enumerate(sec.iter_relocations()):
                    self.plt[i] = dynsym.get_symbol(r["r_info_sym"]).name
        plt = self.elf.get_section_by_name(".plt")
        self.plt_base = plt["sh_addr"] if plt else None
        self.strcache = {}

    def off(self, va):
        for v, sz, off in self.segs:
            if v <= va < v + sz:
                return off + va - v
        return None

    def read(self, va, n):
        o = self.off(va)
        if o is None:
            return b""
        self.f.seek(o)
        return self.f.read(n)

    def word(self, va):
        b = self.read(va, 4)
        return struct.unpack("<I", b)[0] if len(b) == 4 else None

    def cstr(self, va, maxlen=120):
        if va in self.strcache:
            return self.strcache[va]
        b = self.read(va, maxlen)
        s = b.split(b"\0")[0] if b else b""
        out = s.decode("latin1") if s and all(32 <= c < 127 or c in (9, 10) for c in s) else None
        self.strcache[va] = out
        return out

    def name(self, va):
        va &= ~1
        if va in self.syms:
            return self.syms[va]
        if self.plt_base is not None:
            # ARM PLT: 20-byte header, then 12-byte stubs; Thumb may use 32-bit stubs.
            d = va - self.plt_base - 20
            if d >= 0 and d % 12 == 0 and d // 12 in self.plt:
                return self.plt[d // 12] + "@plt"
        return None


def disasm(b, start, end, thumb):
    data = b.read(start, end - start)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
    md.skipdata = True
    return list(md.disasm(data, start))


def annotate(b, ins):
    note = ""
    op = ins.op_str
    if ins.mnemonic.startswith("bl") or ins.mnemonic in ("b", "b.w", "b.n") or ins.mnemonic.startswith("b.") or ins.mnemonic.startswith("blx"):
        for tok in op.replace(",", " ").split():
            if tok.startswith("#0x"):
                try:
                    t = int(tok[1:], 16) & ~1
                except ValueError:
                    continue
                n = b.name(t)
                if n:
                    note = "; -> %s" % n
    # literal loads: ldr rX, [pc, #imm]
    if ins.mnemonic.startswith("ldr") and "[pc" in op:
        try:
            imm = int(op.split("#")[-1].rstrip("]"), 0)
        except ValueError:
            imm = None
        if imm is not None:
            # ARM: PC = address + 8 (word aligned); Thumb: PC = (address + 4) & ~3
            pc = (ins.address + 8) & ~3 if len(ins.bytes) == 4 else (ins.address + 4) & ~3
            lit = pc + imm
            w = b.word(lit)
            if w is not None:
                s = b.cstr(w)
                note = "; [%s]=0x%08x%s" % (hex(lit), w, ' "%s"' % s if s else "")
    return note


def cmd_range(b, start, end):
    thumb = bool(start & 1)
    start &= ~1
    for ins in disasm(b, start, end, thumb):
        n = b.name(ins.address)
        if n:
            print("\n%s <%s>:" % (hex(ins.address), n))
        print("%6x:  %-8s %-40s %s" % (ins.address, ins.mnemonic, ins.op_str, annotate(b, ins)))


def cmd_callers(b, target):
    target &= ~1
    start, size, _ = b.segs[0]
    for ins in disasm(b, start | (1 if (start & 1) else 0), start + size, False):
        pass
    # need mixed mode: scan both modes per 2-byte alignment via capstone on whole file in ARM, and thumb
    found = []
    for thumb in (False, True):
        for ins in disasm(b, start, start + size, thumb):
            if ins.mnemonic.startswith("bl") and not ins.mnemonic.startswith("blx"):
                for tok in ins.op_str.replace(",", " ").split():
                    if tok.startswith("#0x") and (int(tok[1:], 16) & ~1) == target:
                        found.append(ins.address)
    for a in sorted(set(found)):
        print(hex(a), "->", hex(target), b.name(target) or "")


def main():
    b = Bin(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == "range":
        cmd_range(b, int(sys.argv[3], 16), int(sys.argv[4], 16))
    elif cmd == "callers":
        cmd_callers(b, int(sys.argv[3], 16))
    elif cmd == "strref":
        va = int(sys.argv[3], 16)
        start, size, _ = b.segs[0]
        for thumb in (False, True):
            for ins in disasm(b, start, start + size, thumb):
                if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
                    if '=%s' % hex(va) in annotate(b, ins):
                        print("%s %6x: %-8s %s %s" % ("T" if thumb else "A", ins.address, ins.mnemonic, ins.op_str, annotate(b, ins)))
    elif cmd == "syms":
        for a, n in sorted(b.syms.items()):
            print(hex(a), n)
    elif cmd == "plt":
        for i, n in sorted(b.plt.items()):
            print(hex(b.plt_base + 20 + 12 * i), n)


if __name__ == "__main__":
    sys.exit(main())
