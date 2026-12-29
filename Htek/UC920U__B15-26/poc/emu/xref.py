#!/usr/bin/env python3
"""Find direct BL/B/BLX callers (ARM + Thumb-2 encodings) and literal references in /usr/bin/voip.

  python xref.py <voip> <target_hex> [...]
"""
import struct
import sys

path, targets = sys.argv[1], [int(t, 16) for t in sys.argv[2:]]
buf = open(path, "rb").read()
BASE = 0x10000
TEXT_V, TEXT_OFF, TEXT_SZ = 0x1EA00, 0xEA00, 0x65C324


def sx(v, bits):
    return v - (1 << bits) if v & (1 << (bits - 1)) else v


for t in targets:
    print(f"== callers / references of 0x{t:x}")
    n = 0
    for off in range(TEXT_OFF, TEXT_OFF + TEXT_SZ - 4, 2):
        va = off + BASE
        hw1, hw2 = struct.unpack_from("<HH", buf, off)
        w = hw1 | hw2 << 16
        # ARM BL / B
        if (off & 3) == 0 and (w & 0x0E000000) in (0x0A000000,) and (w >> 24) in (0xEB, 0xEA):
            if va + 8 + (sx(w & 0xFFFFFF, 24) << 2) == t:
                kind = "ARM bl" if w >> 24 == 0xEB else "ARM b "
                lr = " (returns to 0x%x)" % (va + 4) if w >> 24 == 0xEB else ""
                print(f"  0x{va:06x} {kind} -> 0x{t:x}{lr}")
                n += 1
        # Thumb-2 BL
        if 0xF000 <= hw1 <= 0xF7FF and 0xD000 <= hw2 <= 0xFFFF and (hw2 & 0xD000) == 0xD000 and (hw2 & 0x0C00) != 0x0C00:
            s, i1, i2 = hw1 >> 10 & 1, hw2 >> 13 & 1, hw2 >> 11 & 1
            i1b, i2b = 1 - s ^ i1, 1 - s ^ i2
            imm = (s << 24) | (i1b << 23) | (i2b << 22) | ((hw1 & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
            imm = sx(imm, 25)
            if va + 4 + imm == (t & ~1):
                h = "blx" if (hw2 & 0x1000) else "bl"
                print(f"  0x{va:06x} Thumb {h} -> 0x{t & ~1:x} (lr 0x{va + 4 | 1:x})")
                n += 1
    # literal-pool words equal to the address (function pointers / string refs)
    for off in range(0, len(buf) - 3, 4):
        if struct.unpack_from("<I", buf, off)[0] in (t, t | 1):
            va = off + BASE if off < 0x7425EC else off
            print(f"  literal word at 0x{va:06x} = 0x{struct.unpack_from('<I', buf, off)[0]:x}")
            n += 1
            if n > 60:
                break
    print(f"  ({n} hits)")
