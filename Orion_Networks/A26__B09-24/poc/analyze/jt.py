#!/usr/bin/env python3
"""jump table dump: jt.py <elf> <tableaddr_hex> <count> ; entries are gp-relative (entry + _gp)"""
import sys, struct
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], 'rb')); data = open(sys.argv[1], 'rb').read()
gp = None
for s in e.get_section_by_name('.symtab').iter_symbols():
    if s.name == '_gp': gp = s['st_value']
t = int(sys.argv[2], 16)
secs = [(seg['p_vaddr'], seg['p_filesz'], seg['p_offset']) for seg in e.iter_segments() if seg['p_type'] == 'PT_LOAD']
o = [t - va + off for va, sz, off in secs if va <= t < va + sz][0]
for i in range(int(sys.argv[3])):
    v = struct.unpack('>i', data[o + 4*i: o + 4*i + 4])[0]
    print("  [%d] -> %#010x" % (i, (v + gp) & 0xffffffff))
