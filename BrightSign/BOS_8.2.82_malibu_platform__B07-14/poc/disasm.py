#!/usr/bin/env python3
"""Disassemble a virtual-address range of an ELF with capstone (author tool for CVE report B07-14).

usage: disasm.py <elf> <start_va> <end_va> [annot.json]

Prints "va: mnemonic operands" for the real instruction bytes found in the ELF
(VA -> file offset through the PT_LOAD headers).  Trailing `;` comments are
resolved by this tool or supplied by the author (annot.json = {"0xva": "text"}):
  - call targets are named from .rela.plt (e.g. `bl #0x410f68 ; gcry_md_read@plt`);
    conditional/unconditional branch targets are echoed (`-> 0x...`)
  - arm64 `adrp`+`add` / `adrp`+`ldr(bsd/h)` pairs are resolved to an absolute
    address; printable C strings in the image are echoed verbatim.
"""
import json
import re
import sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM
from elftools.elf.elffile import ELFFile

ADR_ADPR = re.compile(r"(\w+), #?(0x[0-9a-f]+)")
ADD_IMM = re.compile(r"(\w+), (\w+), (#[^,\[]+)")
MEM_IMM = re.compile(r"\w+, \[(\w+)(?:, (#[^,\]]+))?\]")
TARGET = re.compile(r"#(0x[0-9a-f]+)")


def imm(s):
    return int(s.lstrip("#"), 0)


class Image(object):
    def __init__(self, path):
        self.blob = open(path, "rb").read()
        elf = ELFFile(open(path, "rb"))
        self.segs = [(s["p_vaddr"], s["p_offset"], s["p_filesz"], s["p_flags"])
                     for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
        got, plt_sec = {}, None
        for sec in elf.iter_sections():
            if sec.header["sh_type"] in ("SHT_RELA", "SHT_REL") and sec.header["sh_flags"] & 2:  # SHF_ALLOC
                symtab = elf.get_section(sec.header["sh_link"])
                for r in sec.iter_relocations():
                    name = symtab.get_symbol(r["r_info_sym"]).name
                    if name:
                        got[r["r_offset"]] = name
            if sec.name == ".plt":
                plt_sec = (sec.header["sh_addr"], sec.header["sh_offset"], sec.header["sh_size"])
        self.plt = self._plt_names(got, plt_sec) if plt_sec else {}

    def off(self, va):
        for p_va, p_off, p_sz, _fl in self.segs:
            if p_va <= va < p_va + p_sz:
                return va - p_va + p_off
        return None

    def _plt_names(self, got, plt_sec):
        """Map the first instruction of every PLT stub (`adrp x16,page ; ldr x17,[x16,#off]`) to its symbol."""
        md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
        names, page = {}, None
        p_va, p_off, p_sz = plt_sec
        for ins in md.disasm(self.blob[p_off:p_off + p_sz], p_va):
            m = ADR_ADPR.fullmatch(ins.op_str)
            if ins.mnemonic == "adrp" and m and m.group(1) == "x16":
                page = int(m.group(2), 16)
                continue
            m = re.fullmatch(r"x17, \[x16(?:, (#[^]]+))?\]", ins.op_str)
            if ins.mnemonic == "ldr" and page is not None and m:
                slot = page + (imm(m.group(1)) if m.group(1) else 0)
                if slot in got:
                    names[ins.address - 4] = got[slot]
            page = None
        return names

    def cstring(self, va, maxlen=80):
        off = self.off(va)
        if off is None:
            return None
        end = off
        while end < len(self.blob) and end - off < maxlen and self.blob[end] != 0:
            end += 1
        if end == off or end >= len(self.blob):
            return None
        raw = self.blob[off:end]
        if not all(32 <= c < 127 or c in (9, 10) for c in raw):
            return None
        return raw.decode("ascii")


def disasm(img, start, end, annot=None):
    annot = annot or {}
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    off = img.off(start)
    pages, rows = {}, []
    for ins in md.disasm(img.blob[off:off + (end - start)], start):
        ops, mn, notes = ins.op_str, ins.mnemonic, []
        m = ADR_ADPR.fullmatch(ops)
        if mn == "adrp" and m:
            pages[m.group(1)] = int(m.group(2), 16)
        else:
            m = ADD_IMM.fullmatch(ops)
            n = MEM_IMM.fullmatch(ops)
            if mn == "add" and m and m.group(2) in pages:
                addr = pages[m.group(2)] + imm(m.group(3))
                pages[m.group(1)] = addr
                s = img.cstring(addr)
                notes.append("= 0x%x%s" % (addr, " %r" % s if s else ""))
            elif mn in ("ldr", "ldur", "ldrb", "ldrh", "str", "strb") and n and n.group(1) in pages:
                addr = pages[n.group(1)] + (imm(n.group(2)) if n.group(2) else 0)
                s = img.cstring(addr)
                notes.append("[0x%x]%s" % (addr, " %r" % s if s else ""))
        m = TARGET.search(ops)
        if mn == "bl" and m:
            if int(m.group(1), 16) in img.plt:
                notes.append(img.plt[int(m.group(1), 16)])
        elif (mn == "b" or mn.startswith("b.") or mn in ("cbz", "cbnz", "tbz", "tbnz")) and m:
            notes.append("-> %s" % m.group(1))
        if ("0x%x" % ins.address) in annot:
            notes.append(annot["0x%x" % ins.address])
        rows.append((ins.address, mn, ops, "  ".join(notes)))
    return rows


def main(argv):
    img = Image(argv[1])
    start, end = int(argv[2], 0), int(argv[3], 0)
    annot = json.load(open(argv[4])) if len(argv) > 4 else {}
    rows = disasm(img, start, end, annot)
    w = max(len(r[2]) for r in rows)
    for va, mn, ops, note in rows:
        print(("  %x: %-7s %-*s" % (va, mn, w, ops) + ("   ; " + note if note else "")).rstrip())


if __name__ == "__main__":
    main(sys.argv)
