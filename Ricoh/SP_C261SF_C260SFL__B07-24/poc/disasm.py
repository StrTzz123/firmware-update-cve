#!/usr/bin/env python3
"""Capstone disassembly helper for the raw ARM (LE, VA=0) images of B07-24.

    disasm.py <image.bin> <base_hex> <start_hex:length_hex> [...]

`base` is the VA of image offset 0 (0 for main.bin, 0xF0800040 for loader.bin).
pc-relative loads are annotated with the literal, string references with text.
"""
import struct
import sys
from pathlib import Path

import capstone as c

img = Path(sys.argv[1]).read_bytes()
base = int(sys.argv[2], 16)
md = c.Cs(c.CS_ARCH_ARM, c.CS_MODE_ARM)
md.detail = True


def rd(addr, n):
    o = addr - base
    if 0 <= o and o + n <= len(img):
        return img[o:o + n]
    return None


def cstr(addr, maxlen=90):
    b = rd(addr, maxlen)
    if not b:
        return None
    s = b.split(b"\0")[0]
    if len(s) >= 3 and all(32 <= x < 127 or x in (9, 10) for x in s):
        return s.decode().replace("\n", "\\n")
    return None


for spec in sys.argv[3:]:
    start, n = (int(v, 16) for v in spec.split(":"))
    print(f"---- {start:#010x} (+{n:#x})")
    for i in md.disasm(rd(start, n), start):
        line = f"{i.address:08x}  {i.bytes.hex()}  {i.mnemonic:9} {i.op_str}"
        # literal pools: ldr rX, [pc, #imm]
        if i.mnemonic.startswith("ldr") and "[pc" in i.op_str:
            try:
                imm = int(i.op_str.split("#")[1].rstrip("]"), 0)
                a = i.address + 8 + imm
                b = rd(a, 4)
                if b:
                    v = struct.unpack("<I", b)[0]
                    line += f"   ; [{a:08x}] = {v:#010x}"
                    s = cstr(v)
                    if s:
                        line += f'  "{s[:58]}"' + ("..." if len(s) > 58 else "")
            except Exception:
                pass
        if i.mnemonic in ("bl", "b", "blx") and i.op_str.startswith("#"):
            t = int(i.op_str[1:], 16)
            s = cstr(t)
            if s:
                line += f'   ; "{s[:58]}"' + ("..." if len(s) > 58 else "")
        if i.mnemonic == "add" and "pc" in i.op_str:
            # add rX, pc, #imm  (ADR) -> string?
            try:
                imm = int(i.op_str.split("#")[1], 0)
                a = ((i.address + 8) & ~3) + imm
                s = cstr(a)
                if s:
                    line += f'   ; [{a:08x}] "{s[:40]}"' + ("..." if len(s) > 40 else "")
                else:
                    line += f"   ; [{a:08x}]"
            except Exception:
                pass
        if i.mnemonic.startswith("b") and i.op_str.startswith("#") is False and i.mnemonic in ("blx", "bx"):
            pass
        print(line)
