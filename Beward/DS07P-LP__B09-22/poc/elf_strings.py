#!/usr/bin/env python3
"""Print NUL-terminated strings / dwords at virtual addresses of an ELF32 LE file.

Usage: python elf_strings.py <elf> <va> [<va> ...]      (string)
       python elf_strings.py <elf> --words <va> <count> (u32 array, e.g. a jump table)
"""
import struct
import sys


def segs_of(data):
    phoff, = struct.unpack_from('<I', data, 0x1c)
    phentsize, phnum = struct.unpack_from('<HH', data, 0x2a)
    out = []
    for i in range(phnum):
        t, off, va, _pa, fsz, _msz, _fl, _al = struct.unpack_from('<8I', data, phoff + i * phentsize)
        if t == 1:
            out.append((va, off, fsz))
    return out


def read(data, segs, va, n):
    v, o, sz = next(s for s in segs if s[0] <= va < s[0] + s[2])
    return data[o + va - v: o + va - v + n]


def main():
    data = open(sys.argv[1], 'rb').read()
    segs = segs_of(data)
    if sys.argv[2] == '--words':
        va, n = int(sys.argv[3], 0), int(sys.argv[4], 0)
        for i, (w,) in enumerate(struct.iter_unpack('<I', read(data, segs, va, 4 * n))):
            print('%#x: [%d] %#x' % (va + 4 * i, i, w))
        return
    for a in sys.argv[2:]:
        va = int(a, 0)
        raw = read(data, segs, va, 160).split(b'\0', 1)[0]
        try:
            txt = raw.decode('ascii')
        except UnicodeDecodeError:
            txt = repr(raw)
        print('%#x: %r' % (va, txt))


if __name__ == '__main__':
    main()
