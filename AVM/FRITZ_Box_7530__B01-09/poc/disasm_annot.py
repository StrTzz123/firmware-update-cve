#!/usr/bin/env python3
"""Annotated ARM disassembly of selected functions (B01-09).

Usage: python -I disasm_annot.py <elf> <out.txt> <func@addr:size> [...]

Resolves `ldr rX,[pc,#imm]` literal words and `add rX,pc,rY` / `adr` PC-relative
strings, names PLT stubs from .rel.plt and marks bl/b targets that are defined symbols.
"""
import struct
import sys


class Elf:
    def __init__(self, path):
        self.b = open(path, "rb").read()
        self.phoff, self.shoff = struct.unpack_from("<II", self.b, 0x1C)
        self.phentsize, self.phnum = struct.unpack_from("<HH", self.b, 0x2A)
        self.sections = []
        shentsize, shnum, shstrndx = struct.unpack_from("<HHH", self.b, 0x2E)
        shs = [struct.unpack_from("<10I", self.b, self.shoff + k * shentsize) for k in range(shnum)]
        stro = shs[shstrndx][4]

        def nm(off):
            return self.b[stro + off: self.b.index(b"\0", stro + off)].decode()
        for s in shs:
            self.sections.append([nm(s[0]), s[3], s[4], s[1], s[5]])  # name, addr, off, type, size
        self.symbols = {}
        for name, addr, off, typ, size in self.sections:
            if typ == 2:  # SYMTAB
                strtab = [s for s in self.sections if s[2] == shs[[h for h, x in enumerate(shs) if x[3] == 2][0]][6]][0]
                for k in range(size // 16):
                    st_name, st_value, _sz, st_info, _o, st_shndx = struct.unpack_from("<IIIBBH", self.b, off + k * 16)
                    n = self.b[strtab[2] + st_name: self.b.index(b"\0", strtab[2] + st_name)].decode("latin1")
                    if n and st_value:
                        self.symbols.setdefault(st_value & ~1, n)
        self.plt = {}
        rel = [s for s in self.sections if s[0] == ".rel.plt"]
        plt = [s for s in self.sections if s[0] == ".plt"]
        dynsym = [s for s in self.sections if s[0] == ".dynsym"][0]
        dynstr = [s for s in self.sections if s[0] == ".dynstr"][0]
        for r in rel:
            for k in range(r[4] // 8):
                r_off, r_info = struct.unpack_from("<II", self.b, r[2] + k * 8)
                st_name = struct.unpack_from("<I", self.b, dynsym[2] + (r_info >> 8) * 16)[0]
                n = self.b[dynstr[2] + st_name: self.b.index(b"\0", dynstr[2] + st_name)].decode("latin1")
                if plt:
                    self.plt[plt[0][1] + 20 + 12 * k] = n

    def off(self, va):
        for k in range(self.phnum):
            p_type, p_off, p_va, _pa, p_filesz = struct.unpack_from("<5I", self.b, self.phoff + k * self.phentsize)
            if p_type == 1 and p_va <= va < p_va + p_filesz:
                return va - p_va + p_off
        raise ValueError("vaddr 0x%x not mapped" % va)

    def word(self, va):
        return struct.unpack_from("<I", self.b, self.off(va))[0]

    def cstr(self, va, maxlen=70):
        o = self.off(va)
        s = self.b[o: self.b.index(b"\0", o)]
        return s[:maxlen].decode("latin1")


def run(path, out, specs):
    import capstone
    e = Elf(path)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
    md.detail = True
    lines = []
    for spec in specs:
        name_rng = spec.split("@")
        name = name_rng[0]
        a, s = name_rng[1].split(":")
        start, size = int(a, 16), int(s, 16)
        lines.append("==== %s  %s  0x%x-0x%x" % (name, path.rsplit("/", 2)[-2] + "/" + path.rsplit("/", 1)[-1], start, start + size))
        regs = {}
        code = e.b[e.off(start): e.off(start) + size]
        for ins in md.disasm(code, start):
            ann = ""
            ops = ins.op_str.replace(" ", "")
            try:
                tgt = int(ops.lstrip("#"), 16) if ops.startswith("#") else None
            except ValueError:
                tgt = None
            if ins.mnemonic in ("bl", "b", "blx", "blne", "bne", "beq", "bgt", "blt", "ble", "bge", "bhi", "bls", "bcc", "bcs", "bpl", "bmi") and tgt is not None and "pc" not in ops:
                n = e.plt.get(tgt) or e.symbols.get(tgt)
                if n:
                    ann += "   ; -> %s" % n
            if ins.mnemonic.startswith("ldr") and "[pc" in ops and "#" in ops:
                imm = int(ops.split("#")[1].rstrip("]"), 16)  # int("-0x5f8", 16) is already negative
                lit = ((ins.address + 8) & ~3) + imm
                try:
                    val = e.word(lit)
                    dst = ops.split(",")[0]
                    regs[dst] = val
                    ann += "   ; [0x%x]=0x%x" % (lit, val)
                except Exception as ex:
                    ann += "   ; literal? %s" % ex
            if ins.mnemonic == "add" and ops.endswith(",pc") is False and ",pc," in ops:
                dst, pc, src = ops.split(",")
                if src in regs:
                    addr = ins.address + 8 + regs[src]
                    regs[dst] = addr
                    try:
                        s = e.cstr(addr)
                        ann += '   ; %s=0x%x "%s"' % (dst, addr, s)
                    except Exception:
                        ann += "   ; %s=0x%x" % (dst, addr)
                elif ops.split(",")[1] == "pc":
                    pass
            if ins.mnemonic == "adr":
                pass
            lines.append("%8x:  %-8s %s%s" % (ins.address, ins.mnemonic, ins.op_str, ann))
        lines.append("")
    with open(out, "w") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2], sys.argv[3:])
