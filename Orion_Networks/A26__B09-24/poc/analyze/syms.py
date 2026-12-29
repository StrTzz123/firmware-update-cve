#!/usr/bin/env python3
"""list .symtab functions matching regex. usage: syms.py <elf> <regex>"""
import sys, re
from elftools.elf.elffile import ELFFile
f = open(sys.argv[1], 'rb'); e = ELFFile(f)
st = e.get_section_by_name('.symtab')
pat = re.compile(sys.argv[2])
rows = []
for s in st.iter_symbols():
    if s['st_info']['type'] == 'STT_FUNC' and pat.search(s.name):
        rows.append((s['st_value'], s['st_size'], s.name))
for v, sz, n in sorted(rows):
    print("%08x %6d %s" % (v, sz, n))
print(len(rows), "functions")
