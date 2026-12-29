#!/usr/bin/env python3
"""Annotated disassembly of a range of app.bin: resolves lui/addiu|ori pairs to the constant they
build and appends the C string found there (if any).

Usage: python3 -I disasm_annot.py <app.bin> <lo_va> <hi_va>
"""
import sys
from pathlib import Path

import capstone as cs

sys.path.insert(0, str(Path(__file__).resolve().parent))      # -I: add the script's own directory

from mips import Image

BASE = 0x80000000
_dis = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)


def annotated(im, lo, hi):
    """Annotated disassembly of app image `im` between VAs `lo` and `hi` (one string per instruction)."""
    ins = list(_dis.disasm(im.bytes(lo, hi - lo), lo))
    hi_part = {}                       # reg -> (imm, index) of the pending lui
    note = {}
    for idx, i in enumerate(ins):
        if i.mnemonic == "lui":
            r, imm = i.op_str.split(", ")
            hi_part[r] = (int(imm, 16), idx)
        elif i.mnemonic in ("addiu", "ori") and len(i.op_str.split(", ")) == 3:
            dst, src, imm = [p.strip() for p in i.op_str.split(", ")]
            if src in hi_part and idx - hi_part[src][1] <= 12:
                val = (hi_part[src][0] << 16) + int(imm, 16)      # capstone prints addiu immediates signed
                val &= 0xFFFFFFFF
                s = im.cstr(val, 80) if BASE <= val < BASE + len(im.data) else b""
                if s and all(32 <= c < 127 for c in s[:40]) and len(s) >= 2:
                    note[idx] = f"{val:#010x} -> {s[:70].decode('latin1')!r}"
                else:
                    note[idx] = f"{val:#x}"
    return [f"{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:9s} {i.op_str:34s}"
            + (f"; {note[idx]}" if idx in note else "") for idx, i in enumerate(ins)]


def main():
    im = Image(sys.argv[1])
    lo, hi = int(sys.argv[2], 16), int(sys.argv[3], 16)
    print("\n".join(annotated(im, lo, hi)))


if __name__ == "__main__":
    main()
