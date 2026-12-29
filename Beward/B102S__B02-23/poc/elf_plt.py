#!/usr/bin/env python3
"""Resolve ARM PLT stub addresses of an ELF32 LE executable to dynamic symbol names.

Usage: python elf_plt.py <elf> <stub_va> [<stub_va> ...]

Decodes each 12-byte stub (add ip,pc,#n; add ip,ip,#n; ldr pc,[ip,#n]!) to get the GOT slot and
looks the slot up in .rel.plt (SHT_REL, sh_link -> .dynsym, r_info >> 8 -> symbol index).
"""
import struct
import sys


def main():
    data = open(sys.argv[1], 'rb').read()
    e_phoff, e_shoff, = struct.unpack_from('<II', data, 0x1c)
    _e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHHHH', data, 0x2a)
    ph = [struct.unpack_from('<8I', data, e_phoff + i * 32) for i in range(e_phnum)]
    loads = [(p[2], p[1], p[4]) for p in ph if p[0] == 1]

    def off(va, n):
        v, o, sz = next(s for s in loads if s[0] <= va < s[0] + s[2])
        return o + va - v

    sh = [struct.unpack_from('<10I', data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    stroff = sh[e_shstrndx][4]
    names = [data[stroff + s[0]:].split(b'\0', 1)[0].decode() for s in sh]
    dynsym = dynstr = None
    relplt = []
    for s, name in zip(sh, names):
        if name == '.dynsym':
            dynsym = s
        elif name == '.dynstr':
            dynstr = s
        elif name == '.rel.plt':
            relplt = s

    def sym(idx):
        st_name, = struct.unpack_from('<I', data, dynsym[4] + 16 * idx)
        start = dynstr[4] + st_name
        return data[start:].split(b'\0', 1)[0].decode()

    got2sym = {}
    for i in range(relplt[5] // 8):
        r_offset, r_info = struct.unpack_from('<II', data, relplt[4] + 8 * i)
        got2sym[r_offset] = sym(r_info >> 8)
    for a in sys.argv[2:]:
        va = int(a, 0)
        o = off(va, 12)
        w0, w1, w2 = struct.unpack_from('<3I', data, o)
        # add ip, pc, #imm (rot/imm8) ; add ip, ip, #imm ; ldr pc, [ip, #imm]!
        def expanded(w):
            rot, imm = (w >> 8) & 0xf, w & 0xff
            return (imm >> (2 * rot)) | (imm << (32 - 2 * rot)) & 0xffffffff
        got = va + 8 + expanded(w0) + expanded(w1) + (w2 & 0xfff)
        print('%#x -> GOT %#x -> %s' % (va, got, got2sym.get(got, '?')))


if __name__ == '__main__':
    main()
