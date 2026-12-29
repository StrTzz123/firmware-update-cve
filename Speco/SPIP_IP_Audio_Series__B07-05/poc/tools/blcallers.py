#!/usr/bin/env python3
"""Linear-scan BL caller finder (no decoding needed, immune to embedded data).
usage: blcallers.py <elf> <target_hex> [...]"""
import sys, struct
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], 'rb'))
targets = [int(x, 16) for x in sys.argv[2:]]
hits = {t: [] for t in targets}
for s in e.iter_sections():
    if s['sh_type'] != 'SHT_PROGBITS' or not (s['sh_flags'] & 0x4):
        continue
    d = s.data(); base = s['sh_addr']
    for o in range(0, len(d) - 3, 4):
        w = struct.unpack_from('<I', d, o)[0]
        if (w & 0x0e000000) != 0x0a000000:
            continue
        imm = w & 0xffffff
        if imm & 0x800000:
            imm -= 0x1000000
        t = (base + o + 8 + (imm << 2)) & 0xffffffff
        if t in hits:
            hits[t].append(base + o)
for t in targets:
    print('callers of 0x%x (%d): %s' % (t, len(hits[t]), ' '.join('0x%x' % a for a in hits[t][:40])))
