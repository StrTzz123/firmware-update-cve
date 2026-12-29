#!/usr/bin/env python3
"""xref.py <flash.bin> <target>... : find ARM BL/B instructions (any cond) and literal words pointing at targets."""
import sys, struct
d = open(sys.argv[1], 'rb').read()
def sx24(v): return v - (1 << 24) if v & 0x800000 else v
targets = {int(t, 0): t for t in sys.argv[2:]}
for pc in range(0, 0x40000, 4):
    w = struct.unpack_from('<I', d, pc)[0]
    if (w >> 28) != 0xf and (w & 0x0e000000) == 0x0a000000:
        t = pc + 8 + (sx24(w & 0xffffff) << 2)
        if t in targets:
            print("  %08x: %s -> %08x" % (pc, 'BL' if (w & 0x01000000) else 'B ', t))
    elif w in targets:
        print("  [%08x] = %08x (literal)" % (pc, w))
