#!/usr/bin/env python3
"""Decode the CGI handler table of ix3000: an array of 8-byte records {void (*handler)(); char *name}.

Usage: python3 elf_cgitable.py <ix3000> [name ...]
Without names every table entry is printed; with names only the matching ones.
Virtual address = file offset + 0x10000 for the first LOAD segment (readelf -lW ix3000).
Standard library only.
"""
import re
import struct
import sys


def main():
    data = open(sys.argv[1], 'rb').read()
    wanted = set(sys.argv[2:])
    phoff, = struct.unpack_from('<I', data, 0x1c)
    phentsize, phnum = struct.unpack_from('<HH', data, 0x2a)
    segs = [struct.unpack_from('<8I', data, phoff + i * phentsize) for i in range(phnum)]

    def off(va):
        for t, o, v, _p, fs, _m, _f, _a in segs:
            if t == 1 and v <= va < v + fs:
                return o + va - v
        return None

    def is_code(va):
        return any(t == 1 and v <= va < v + fs and f & 1 for t, o, v, _p, fs, _m, f, _a in segs)

    def cstr(va):
        o = off(va)
        if o is None:
            return None
        raw = data[o:o + 48].split(b'\0', 1)[0]
        if not raw or len(raw) >= 48 or not all(32 <= c < 127 for c in raw):
            return None
        return raw.decode('ascii')

    entries = []
    for t, o, v, _p, fs, _m, _f, _a in segs:
        if t != 1:
            continue
        for pos in range(o, o + fs - 8, 4):
            fn, namep = struct.unpack_from('<II', data, pos)
            name = cstr(namep)
            # the word before the record is the previous record's handler (or not a string pointer)
            if name and is_code(fn) and 0x39000 <= v + pos - o < 0x39d00 and re.match(r'^[A-Za-z0-9_]+(\.asp)?$', name):
                entries.append((v + pos - o, name, fn))
    for va, name, fn in sorted(entries):
        if not wanted or name in wanted:
            print('%#x: { name = "%s", handler = %#x }' % (va, name, fn))


if __name__ == '__main__':
    main()
