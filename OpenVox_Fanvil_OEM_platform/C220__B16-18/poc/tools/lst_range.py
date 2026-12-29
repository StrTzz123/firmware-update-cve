#!/usr/bin/env python3
"""Clean excerpt of an llvm-objdump Thumb listing between two addresses (hex): drops the '@ imm' suffix and
the '<sym+0x..>' target labels, keeps <name@plt> and the real address column.
usage: lst_range.py <llvm-objdump.txt> <start_hex> <end_hex-inclusive>"""
import re, sys
a, b = int(sys.argv[2], 16), int(sys.argv[3], 16)
for l in open(sys.argv[1]):
    m = re.match(r'^\s+([0-9a-f]+):\s+(.*)$', l)
    if not m or not (a <= int(m.group(1), 16) <= b): continue
    ins = re.sub(r' @ imm = #-?0x[0-9a-f]+', '', m.group(2))
    ins = re.sub(r'<[A-Za-z_0-9]+\+0x[0-9a-f]+>', '', ins)
    ins = re.sub(r'\s*$', '', ins)
    print('%6s:  %s' % (m.group(1), ins.replace('\t', ' ')))
