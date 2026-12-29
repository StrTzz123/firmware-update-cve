#!/usr/bin/env python3
"""Map PLT stub addresses of an ARM ELF to imported symbol names (GNU ARM PLT: add ip,pc,#a; add ip,ip,#b; ldr pc,[ip,#c]!).

Usage: plt.py <elf>            -> every stub
       plt.py <elf> <addr>...  -> names for given stub addresses (hex)
"""
import struct, sys
from elftools.elf.elffile import ELFFile


def plt_map(path):
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        rel = None
        for s in elf.iter_sections():
            if s.name in ('.rel.plt', '.rela.plt'):
                rel = s
        symtab = elf.get_section(rel['sh_link']) if rel else None
        got = {}
        if rel is not None:
            for r in rel.iter_relocations():
                sym = symtab.get_symbol(r['r_info_sym'])
                got[r['r_offset']] = sym.name
        plt = elf.get_section_by_name('.plt')
        base, size = plt['sh_addr'], plt['sh_size']
        data = plt.data()
    out = {}
    for a in range(base + 20, base + size, 12):
        i = a - base
        w = struct.unpack_from('<III', data, i)
        if (w[0] & 0xFFFFF000) == 0xE28FC000 and (w[1] & 0xFFFFF000) == 0xE28CC000 and (w[2] & 0xFFFFF000) == 0xE5BCF000:
            rot = (w[0] >> 8 & 0xF) * 2
            A = ((w[0] & 0xFF) >> rot | (w[0] & 0xFF) << (32 - rot)) & 0xFFFFFFFF if rot else (w[0] & 0xFF)
            rot = (w[1] >> 8 & 0xF) * 2
            B = ((w[1] & 0xFF) >> rot | (w[1] & 0xFF) << (32 - rot)) & 0xFFFFFFFF if rot else (w[1] & 0xFF)
            slot = a + 8 + A + B + (w[2] & 0xFFF)
            out[a] = got.get(slot, 'got_0x%x' % slot)
    return out


def main():
    m = plt_map(sys.argv[1])
    if len(sys.argv) == 2:
        for a in sorted(m):
            print('0x%06x %s' % (a, m[a]))
    else:
        for a in sys.argv[2:]:
            v = int(a, 16)
            print('0x%06x %s' % (v, m.get(v, '?')))


if __name__ == '__main__':
    main()
