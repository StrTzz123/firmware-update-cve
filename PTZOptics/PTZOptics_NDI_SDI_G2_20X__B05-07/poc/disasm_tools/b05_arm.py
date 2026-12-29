#!/usr/bin/env python3
"""ARM ELF helper for B05-07 static verification (pyelftools + capstone).

usage:
  dis.py info   <elf>                         header / sections / relocations summary
  dis.py str    <elf> [regex]                 printable strings with virtual address
  dis.py dis    <elf> <start_hex> <end_hex>   disassemble range, annotate PC-relative
                                             literal loads (value, and C string if it
                                             points into a string), BL targets via .plt
  dis.py xref   <elf> <addr_hex>              find ADRR/LDR-literal references to addr
  dis.py hex    <elf> <addr_hex> <len>        hexdump at virtual address
"""
import io
import re
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
cs.skipdata = True


class Img:
    def __init__(self, path):
        self.path = path
        self.data = open(path, "rb").read()
        self.elf = ELFFile(io.BytesIO(self.data))
        segs = []
        for seg in self.elf.iter_segments():
            if seg["p_type"] == "PT_LOAD" and seg["p_filesz"]:
                segs.append((seg["p_vaddr"], seg["p_vaddr"] + seg["p_filesz"], seg["p_offset"]))
        segs.sort()
        self.segs = segs
        self.syms = {}
        for sec in self.elf.iter_sections():
            if sec.header["sh_type"] in ("SHT_SYMTAB", "SHT_DYNSYM"):
                for s in sec.iter_symbols():
                    if s.name and s["st_value"]:
                        self.syms.setdefault(s.name, s["st_value"])
        # PLT stubs: stub addr -> symbol name (ARM PLT: add ip, pc, ...; add ip, ip, ...; ldr pc, [ip, #imm]!)
        self.plt = {}
        for sec in self.elf.iter_sections():
            if sec.header["sh_type"] == "SHT_RELA" or sec.header["sh_type"] == "SHT_REL":
                target = self.elf.get_section_by_name(".rel.plt")
                if sec.name != ".rel.plt":
                    continue
                from elftools.elf.relocation import RelocationHandler
                dynsym = self.elf.get_section(sec["sh_link"])
                got = {}
                for r in sec.iter_relocations():
                    sym = dynsym.get_symbol(r["r_info_sym"]).name
                    got[r["r_offset"]] = sym
                self.got = got
        self._scan_plt()

    def _scan_plt(self):
        plt = self.elf.get_section_by_name(".plt")
        if plt is None or not hasattr(self, "got"):
            return
        base = plt["sh_addr"]
        code = plt.data()
        # BFD/ARM links: dynsym st_value of an imported function == its PLT stub address
        for sec in self.elf.iter_sections():
            if sec.header["sh_type"] == "SHT_DYNSYM":
                for s in sec.iter_symbols():
                    if s.name and base <= s["st_value"] < base + len(code):
                        self.plt[s["st_value"]] = s.name

        def rot(w):  # ARM modified immediate imm8 ror (2*rotate)
            r, imm = (w >> 8) & 0xF, w & 0xFF
            return ((imm >> (2 * r)) | (imm << (32 - 2 * r))) & 0xFFFFFFFF if r else imm

        for off in range(20, len(code), 12):
            w0, w1, w2 = struct.unpack_from("<3I", code, off)
            if (w2 & 0xFFFFF000) not in (0xE590F000, 0xE5BCF000, 0xE59CF000) or (w1 & 0xFFFFFF00) != 0xE28CC600:
                continue
            if w1 & 0xF0:
                continue  # rotated offsets: compute below anyway
            pc = base + off + 8
            ip = pc + (rot(w0) if (w0 & 0xFFFFFF00) == 0xE28FC600 else 0)
            ip = (ip + rot(w1)) & 0xFFFFFFFF
            gotaddr = ip + (w2 & 0xFFF)
            if gotaddr in self.got:
                self.plt.setdefault(base + off, self.got[gotaddr])

    def off(self, va):
        for lo, hi, off in self.segs:
            if lo <= va < hi:
                return va - lo + off
        return None

    def read(self, va, n):
        o = self.off(va)
        return None if o is None else self.data[o:o + n]

    def word(self, va):
        b = self.read(va, 4)
        return None if b is None or len(b) < 4 else struct.unpack("<I", b)[1 - 1] if False else struct.unpack("<I", b)[0]

    def cstr(self, va, maxlen=120):
        b = self.read(va, maxlen)
        if b is None:
            return None
        b = b.split(b"\0")[0]
        if len(b) < 3:
            return None
        try:
            s = b.decode("ascii")
        except UnicodeDecodeError:
            return None
        if all(32 <= ord(c) < 127 or c in "\n\r\t" for c in s):
            return s
        return None


def is_thumb(img, va):
    for seg in img.elf.iter_segments():
        if seg["p_type"] == "PT_LOAD" and seg["p_flags"] & 1 and seg["p_vaddr"] <= va < seg["p_vaddr"] + seg["p_memsz"]:
            pass
    return False


def annotate(img, addr, mn, op):
    note = []
    m = re.match(r"^pc, \[pc, #(-?0x[0-9a-f]+|-?\d+)\]", op)
    if mn == "ldr" and m:
        lit = (addr + 8 + int(m.group(1), 0)) & ~3
        w = img.word(lit)
        if w is not None:
            note.append("=%#x" % w)
            s = img.cstr(w)
            if s:
                note.append('"%s"' % s.replace("\n", "\\n"))
    m = re.match(r"^(r\d+|ip|lr), \[pc, #(-?0x[0-9a-f]+|-?\d+)\]", op)
    if mn == "ldr" and m and img.word((addr + 8 + int(m.group(2), 0)) & ~3) is not None:
        w = img.word((addr + 8 + int(m.group(2), 0)) & ~3)
        note.append("[%s=#%#x]" % (m.group(1), w))
    m = re.match(r"^pc, #(-?0x[0-9a-f]+|-?\d+)", op)  # adr
    if mn == "adr" and m:
        t = (addr + 8 + int(m.group(1), 0)) & ~3 if False else addr + 8 + int(m.group(1), 0)
        w = img.word(t)
        s = img.cstr(t)
        note.append("=%#x" % t)
        if s:
            note.append('"%s"' % s.replace("\n", "\\n"))
        elif w is not None:
            note.append("word=%#x" % w)
    if mn in ("add", "sub") and re.match(r"^r\d+, pc, #", op):
        pass
    m = re.match(r"^(b|bl|blx)\s+(#?0x[0-9a-f]+)$", mn + " " + op)
    if mn in ("b", "bl", "blx", "b.w", "bl.w", "blx.w") and op.startswith("#"):
        t = int(op[1:], 0)
        if t in img.plt:
            note.append("<%s@plt>" % img.plt[t])
        elif t in img.syms.values():
            note.append("<%s>" % [k for k, v in img.syms.items() if v == t][0])
    return "  ; " + " ".join(note) if note else ""


def dis_range(img, start, end, thumb=False):
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
    md.skipdata = True
    code = img.read(start, end - start)
    if code is None:
        sys.exit("va not mapped")
    out = []
    for ins in md.disasm(code, start):
        out.append("%8x:  %-8s %-40s%s" % (ins.address, ins.mnemonic, ins.op_str, annotate(img, ins.address, ins.mnemonic, ins.op_str)))
    return out


def main():
    cmd = sys.argv[1]
    img = Img(sys.argv[2])
    if cmd == "info":
        e = img.elf
        print(e.header["e_machine"], "entry=%#x" % e.header["e_entry"], "type", e.header["e_type"])
        for seg in e.iter_segments():
            print("LOAD" if seg["p_type"] == "PT_LOAD" else seg["p_type"], "va=%#x-%#x off=%#x flags=%d" % (seg["p_vaddr"], seg["p_vaddr"] + seg["p_filesz"], seg["p_offset"], seg["p_flags"]))
        for sec in e.iter_sections():
            if sec.name in (".text", ".plt", ".rodata", ".data", ".got", ".init", ".fini", ".bss"):
                print("%-10s addr=%#x size=%#x" % (sec.name, sec["sh_addr"], sec["sh_size"]))
        dyn = e.get_section_by_name(".dynamic")
        if dyn:
            for t in dyn.iter_tags():
                if t.entry.d_tag == "DT_NEEDED":
                    print("NEEDED", t.needed)
        print("plt stubs:", len(img.plt), "named syms:", len(img.syms))
    elif cmd == "str":
        rx = re.compile(sys.argv[3]) if len(sys.argv) > 3 else None
        lo, hi, off = img.segs[0]
        for sec in img.elf.iter_sections():
            if not sec.header["sh_flags"] & 2 or sec.header["sh_type"] == "SHT_NOBITS" or not sec.header["sh_addr"]:
                continue
            base, data = sec.header["sh_addr"], sec.data()
            for m in re.finditer(rb"[\x20-\x7e]{4,}", data):
                s = m.group().decode("latin1")
                if rx and not rx.search(s):
                    continue
                print("%8x  %s" % (base + m.start(), s))
    elif cmd == "dis":
        s, e = int(sys.argv[3], 0), int(sys.argv[4], 0)
        thumb = len(sys.argv) > 5 and sys.argv[5] == "thumb"
        print("\n".join(dis_range(img, s, e, thumb)))
    elif cmd == "xref":
        t = int(sys.argv[3], 0)
        text = img.elf.get_section_by_name(".text")
        code = text.data()
        base = text["sh_addr"]
        for ins in cs.disasm(code, base):
            mn, op = ins.mnemonic, ins.op_str
            hit = False
            m = re.match(r"^\w+, \[pc, #(-?0x[0-9a-f]+|-?\d+)\]", op)
            if mn == "ldr" and m and img.word((ins.address + 8 + int(m.group(1), 0)) & ~3) == t:
                hit = True
                kind = "literal"
            # value-match: literal pool word equals the target address (pointer to string/data)
            if mn == "ldr" and m:
                lit = (ins.address + 8 + int(m.group(1), 0)) & ~3
                w = img.word(lit)
                if w == t and w != lit:
                    print("%8x:  %-8s %-36s -> word %#x == %#x" % (ins.address, mn, op, w, t))
            m = re.match(r"^pc, #(-?0x[0-9a-f]+|-?\d+)", op)
            if mn == "adr" and m and ins.address + 8 + int(m.group(1), 0) == t:
                hit = True
            if mn == "add" and re.match(r"^\w+, pc, #", op):
                pass
            if hit:
                print("%8x:  %-8s %s" % (ins.address, mn, op))
    elif cmd == "hex":
        va, n = int(sys.argv[3], 0), int(sys.argv[4], 0)
        b = img.read(va, n)
        for i in range(0, len(b), 16):
            row = b[i:i + 16]
            print("%8x  %-48s |%s|" % (va + i, " ".join("%02x" % c for c in row), "".join(chr(c) if 32 <= c < 127 else "." for c in row)))
    elif cmd == "callers":
        # callers <elf> <name|addr> [--range lo hi] : BL/BX sites targeting a PLT stub or address
        a = sys.argv[3]
        tgts = {addr: name for addr, name in img.plt.items() if name == a}
        if not tgts and a.startswith("0x"):
            tgts = {int(a, 0): ""}
        if not tgts:
            sys.exit("unknown symbol %r (not in plt/dynsym)" % a)
        lo, hi = 0x9518, 0x4aab8
        args = sys.argv[4:]
        if args and args[0] == "--range":
            lo, hi = int(args[1], 0), int(args[2], 0)
        code = img.read(lo, hi - lo)
        for ins in cs.disasm(code, lo):
            if ins.mnemonic in ("b", "bl", "blx", "bx") and ins.op_str.startswith("#"):
                t = int(ins.op_str[1:], 0)
                if t in tgts:
                    print("%8x:  %-5s %s%s" % (ins.address, ins.mnemonic, ins.op_str, " <%s>" % tgts[t] if tgts[t] else ""))
    elif cmd == "lref":
        # find 4-byte little-endian words equal to addr (pointer tables)
        t = int(sys.argv[3], 0)
        for m in re.finditer(re.escape(struct.pack("<I", t)), img.data):
            va = None
            for lo, hi, off in img.segs:
                if off <= m.start() < off + (hi - lo):
                    va = lo + m.start() - off
            print("word @file %#x va %s" % (m.start(), "%#x" % va if va is not None else "-"))


if __name__ == "__main__":
    main()
