#!/usr/bin/env python3
"""Scratch inspection helper: `inspect_image.py <firmware.bin> <command> ...` (mipsutil.Image based)."""
import hashlib
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mipsutil import Image, BASE  # noqa: E402

img = Image(sys.argv[1])
cmd = sys.argv[2]
args = sys.argv[3:]


def hi_lo_string(va, n=8):
    his = {}
    for k in range(n):
        w = struct.unpack_from(">I", img.bytes(va + 4 * k, 4))[0]
        op, rs, rt, imm = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xFFFF
        if op == 0x0F:
            his[rt] = imm << 16
        elif op == 0x09 and rs == rt and rt in his:
            lo = imm - 0x10000 if imm & 0x8000 else imm
            return img.cstr(his[rt] + lo).decode("latin1").rstrip("\n")
    return None


if cmd == "dis":
    lo = int(args[0], 16)
    n = int(args[1], 16)
    for line in img.disasm(lo, lo + n):
        print(line)
elif cmd == "str":
    for a in args:
        va = int(a, 16)
        try:
            print(f"{va:#010x}: {img.cstr(va, 300).decode('latin1')!r}")
        except Exception as e:  # noqa: BLE001
            print(f"{va:#010x}: <{e}>")
elif cmd == "u32":
    for a in args:
        va = int(a, 16)
        print(f"{va:#010x}: {img.u32(va):#010x}")
elif cmd == "jal":
    target = int(args[0], 16)
    lo = int(args[1], 16) if len(args) > 1 else 0
    hi = int(args[2], 16) if len(args) > 2 else 0x1C00000
    for o in range(lo, hi, 4):
        w = struct.unpack_from(">I", img.data, o)[0]
        if w >> 26 == 3 and ((o + BASE + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2) == target:
            print(f"jal {target:#x} @ {o + BASE:#x}")
elif cmd == "find":
    for a in args:
        needle = a.encode("latin1").decode("unicode_escape").encode("latin1")
        offs, p = [], img.data.find(needle)
        while p != -1 and len(offs) < 50:
            offs.append(p)
            p = img.data.find(needle, p + 1)
        print(f"{needle!r}: {len(offs)} hits: " + " ".join(f"{o:#x}(VA {o + BASE:#x})" for o in offs))
elif cmd == "xref":
    for a in args:
        t = int(a, 16)
        print(f"xrefs -> {t:#x}: " + " ".join(f"{h:#x}" for h in img.xrefs_hi_lo(t)))
elif cmd == "hl":
    for a in args:
        print(f"{a}: {hi_lo_string(int(a, 16))!r}")
