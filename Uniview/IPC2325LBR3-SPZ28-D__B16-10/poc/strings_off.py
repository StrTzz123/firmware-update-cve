#!/usr/bin/env python3
"""Print printable strings of a file with their byte offset (no external tools).

usage: python3 -I strings_off.py <file> [min_len] [regex] [lo_offset hi_offset]
Only standard library; used to locate evidence in the vendor binaries.
For update_move (static, first LOAD segment at file offset 0 / vaddr 0x10000)
the virtual address is file offset + 0x10000.
"""
import re
import sys

data = open(sys.argv[1], 'rb').read()
min_len = int(sys.argv[2]) if len(sys.argv) > 2 else 4
pat = re.compile(sys.argv[3].encode()) if len(sys.argv) > 3 and sys.argv[3] != '-' else None
lo = int(sys.argv[4], 0) if len(sys.argv) > 4 else 0
hi = int(sys.argv[5], 0) if len(sys.argv) > 5 else len(data)
for m in re.finditer(rb'[\x20-\x7e]{%d,}' % min_len, data):
    if not (lo <= m.start() < hi):
        continue
    if pat is None or pat.search(m.group()):
        print('%#08x  %s' % (m.start(), m.group().decode('ascii')))
