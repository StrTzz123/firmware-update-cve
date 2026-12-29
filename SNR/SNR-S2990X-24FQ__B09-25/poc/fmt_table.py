#!/usr/bin/env python3
"""Dump optRuleTbl, the file-format table of nos that fsFileOptGet (0x00EB2990) walks.

R1.0 nos: optRuleTbl @ 0x02A63990 (.data), optRuleNum @ 0x02A64D28 = 11, record size 0x1C8.  For each record
fsFileOptGet returns the format record at rec+0x134 (+0 type, +8 flags, +0xC magicOffset/"off", +0x14 magic,
+0x78 magicOffset of the magic, +0x80 minSize, +0x88 write callback).  Record 7 is the one for "*.img".

usage: fmt_table.py <nos (R1.0)>
"""
import struct, sys
from elftools.elf.elffile import ELFFile

BASE, NUM, STRIDE = 0x2A63990, 0x2A64D28, 0x1C8
f = open(sys.argv[1], 'rb')
elf = ELFFile(f)
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']


def rd(va, n):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            f.seek(va - s['p_vaddr'] + s['p_offset'])
            return f.read(n)
    raise SystemExit('%#x not file-backed (wrong image revision?)' % va)


def cstr(va, n=80):
    return rd(va, n).split(b'\0', 1)[0].decode('latin1')


count = struct.unpack('>I', rd(NUM, 4))[0]
print('optRuleTbl @ %#x, optRuleNum = %d, record size %#x; format record = rec + 0x134' % (BASE, count, STRIDE))
print('%2s %-10s %-8s %-38s %s' % ('#', 'rec', 'match', 'strings: full name | path | extension', 'format record'))
for i in range(count):
    r = BASE + i * STRIDE
    flags = struct.unpack('>I', rd(r, 4))[0]
    fr = r + 0x134
    typ, _, fflags, foff = struct.unpack('>IIII', rd(fr, 16))
    print('%2d %#010x %#06x   [%s | %s | %s]   type=%-3d flags=%#04x magic=%-10r magicOff=%d minSize=%d'
          % (i, r, flags, cstr(r + 4), cstr(r + 0x68), cstr(r + 0xCC), typ, fflags,
             cstr(fr + 0x14, 0x64), struct.unpack('>I', rd(fr + 0x78, 4))[0], struct.unpack('>I', rd(fr + 0x80, 4))[0]))
