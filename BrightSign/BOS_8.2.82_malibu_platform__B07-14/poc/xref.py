#!/usr/bin/env python3
"""xref.py <elf> <va> [<va> ...]  -- find adrp+add / adrp+ldr pairs that build the given addresses.

Scans the executable PT_LOAD segments with capstone and prints, for each requested
virtual address, the instructions that materialise it.  Used to tie log strings to
the code that emits them (the binary is stripped, so there are no symbol names).
"""
import sys

from capstone import Cs, CS_ARCH_ARM64, CS_MODE_ARM

sys.dont_write_bytecode = True               # keep poc/ free of __pycache__
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from disasm import ADR_ADPR, ADD_IMM, MEM_IMM, Image, imm  # noqa: E402


def main(argv):
    img = Image(argv[1])
    wanted = [int(a, 0) for a in argv[2:]]
    md = Cs(CS_ARCH_ARM64, CS_MODE_ARM)
    pages, hits = {}, []
    for p_va, p_off, p_sz, fl in img.segs:
        if not fl & 1:
            continue
        text_end = img.off(0x46a4d0) or p_sz
        pos = img.off(0x4117f8) or p_off          # start of .text (skip headers/PLT data)
        md.skipdata = True                         # do not stop at data-in-text
        for ins in md.disasm(img.blob[p_off:text_end], p_va):
            if ins.address < 0x4117f8:
                continue
            m = ADR_ADPR.fullmatch(ins.op_str)
            if ins.mnemonic == "adrp" and m:
                pages[m.group(1)] = int(m.group(2), 16)
                continue
            if ins.mnemonic == ".byte":            # undecodable data: forget page registers
                pages = {}
                continue
            m, n = ADD_IMM.fullmatch(ins.op_str), MEM_IMM.fullmatch(ins.op_str)
            if ins.mnemonic == "add" and m and m.group(2) in pages:
                addr = pages[m.group(2)] + imm(m.group(3))
                pages[m.group(1)] = addr
                if addr in wanted:
                    hits.append((addr, ins.address, "%s %s" % (ins.mnemonic, ins.op_str)))
            elif ins.mnemonic in ("ldr", "ldrb") and n and n.group(1) in pages:
                addr = pages[n.group(1)] + (imm(n.group(2)) if n.group(2) else 0)
                if addr in wanted:
                    hits.append((addr, ins.address, "%s %s" % (ins.mnemonic, ins.op_str)))
    for w in wanted:
        s = img.cstring(w)
        print("0x%x %r" % (w, s) if s else "0x%x" % w)
        for addr, at, txt in sorted(hits):
            if addr == w:
                print("    referenced at 0x%x: %s" % (at, txt))


if __name__ == "__main__":
    main(sys.argv)
