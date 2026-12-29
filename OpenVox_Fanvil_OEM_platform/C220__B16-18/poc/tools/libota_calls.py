#!/usr/bin/env python3
"""Condensed listing of a function range in an llvm-objdump Thumb listing: only PLT calls and branches.
usage: libota_calls.py <llvm-objdump.txt> <start_addr_hex> <end_addr_hex>"""
import re, sys
L = open(sys.argv[1]).read().split('\n')
a, b = int(sys.argv[2], 16) & ~1, int(sys.argv[3], 16) & ~1
for l in L:
    m = re.match(r'^\s+([0-9a-f]+):\s+(.*)$', l)
    if not m: continue
    ad = int(m.group(1), 16)
    if ad < a or ad >= b: continue
    ins = m.group(2)
    if '@plt' not in ins and not re.search(r'\b(cmp\w*|beq|bne|bgt|bls|bhs|blt|cbz|cbnz|movw|movt)\b', ins): continue
    ins = re.sub(r' @ imm = #?-?0x[0-9a-f]+', '', ins)
    ins = re.sub(r'<[A-Za-z_0-9+]+>\s*', lambda mm: mm.group(0) if '@plt' in ins else '', ins)
    print('%6x  %s' % (ad, ins.strip()[:130]))
