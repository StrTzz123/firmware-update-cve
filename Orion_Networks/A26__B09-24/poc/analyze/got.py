#!/usr/bin/env python3
"""dump GOT slots. usage: got.py <elf> <start_hex> <end_hex>"""
import sys, struct
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], 'rb')); data = open(sys.argv[1], 'rb').read()
secs = [(seg['p_vaddr'], seg['p_filesz'], seg['p_offset']) for seg in e.iter_segments() if seg['p_type'] == 'PT_LOAD']
a2s = {}
for s in e.get_section_by_name('.symtab').iter_symbols():
    if s['st_value'] and s.name and s['st_info']['type'] == 'STT_FUNC': a2s.setdefault(s['st_value'], s.name)
for s in e.get_section_by_name('.dynsym').iter_symbols():
    if s['st_value'] and s.name and s['st_info']['type'] == 'STT_FUNC' and s['st_value'] < 0x400000:
        # dynsym funcs of the exec have absolute addresses; find name by symtab anyway
        pass
def rd(v, n):
    for va, sz, off in secs:
        if va <= v < va + sz: return data[v - va + off: v - va + off + n]
for v in range(int(sys.argv[2], 16), int(sys.argv[3], 16), 4):
    w = struct.unpack('>I', rd(v, 4))[0]
    print("GOT 0x%08x -> 0x%08x %s" % (v, w, a2s.get(w, '')))
