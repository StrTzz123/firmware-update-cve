#!/usr/bin/env python3
"""Scratch helper: pointer / string references in the flash image.
Usage: find_refs.py <firmware.bin> ptr <VA>...        32-bit big-endian pointers equal to VA (address of the word)
       find_refs.py <firmware.bin> refs <VA>...       lui HI + (addiu|ori) LO pairs building VA, any registers, within 12 instructions
       find_refs.py <firmware.bin> words <VA> <n>     n u32 words from VA
"""
import struct
import sys
from pathlib import Path

BASE = 0x80010000
b = Path(sys.argv[1]).read_bytes()
cmd, args = sys.argv[2], [int(a, 16) for a in sys.argv[3:]]


def u32(o):
    return struct.unpack_from(">I", b, o)[0]


def cstr(va, n=120):
    o = va - BASE
    return b[o:b.index(b"\0", o)][:n].decode("latin1")


if cmd == "ptr":
    for t in args:
        needle = struct.pack(">I", t)
        hits, p = [], b.find(needle)
        while p != -1 and len(hits) < 40:
            if p % 4 == 0:
                hits.append(p)
            p = b.find(needle, p + 1)
        print(f"pointer {t:#x}: " + " ".join(f"@{h + BASE:#x}(flash {h:#x})" for h in hits) or f"pointer {t:#x}: none")
elif cmd == "refs":
    N = 0x1C00000
    words = [u32(o) for o in range(0, N, 4)]
    for t in args:
        hi, lo = t >> 16, t & 0xFFFF
        out = []
        for i, w in enumerate(words):
            if w >> 26 == 0x0F and (w & 0xFFFF) == hi:
                for k in range(1, 13):
                    w2 = words[i + k]
                    op = w2 >> 26
                    if op in (0x09, 0x0D) and (w2 & 0xFFFF) == lo:
                        out.append(f"{(i + k) * 4 + BASE:#x}({(i) * 4 + BASE:#x})")
        print(f"refs {t:#x} ({cstr(t)[:40]!r}): " + " ".join(out[:30]) or f"refs {t:#x}: none")
elif cmd == "words":
    va, n = args
    for i in range(n):
        w = u32(va - BASE + 4 * i)
        extra = ""
        if BASE <= w < BASE + len(b) and 32 <= b[w - BASE] < 127:
            extra = " -> " + repr(cstr(w, 60))
        print(f"{va + 4 * i:#010x}: {w:#010x}{extra}")
