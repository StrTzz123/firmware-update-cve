#!/usr/bin/env python3
"""Read NUL-terminated strings at virtual addresses of an ELF (read-only).

usage: python -I elfstr.py <elf> <addr> [<addr> ...]      (addr: 0x... or decimal)
"""
import sys
from elftools.elf.elffile import ELFFile

elf = ELFFile(open(sys.argv[1], 'rb'))
loads = [(s['p_vaddr'], s.data()) for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']

def cstr(va):
    for base, data in loads:
        if base <= va < base + len(data):
            off = va - base
            end = data.find(b'\0', off)
            return data[off:end if end >= 0 else off + 200]
    return None

for a in sys.argv[2:]:
    va = int(a, 0)
    b = cstr(va)
    print('0x%08x  %r' % (va, b.decode('latin1') if b is not None else None))
