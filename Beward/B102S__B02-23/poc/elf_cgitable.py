#!/usr/bin/env python3
"""Decode the GoAhead-style CGI table of ix3000 (array of {handler, name} pairs).

Usage: python elf_cgitable.py <elf> <first_va> <last_va_exclusive>
The table lives at VA 0x22200..0x22400; each 8-byte entry is {void (*handler)(), char *name}.
"""
import struct
import sys

WANTED = ('upgrade_cgi', 'https_cgi', 'com_cgi', 'httpevent_cgi', 'ptpositionset_cgi', 'config_cgi', 'sysparam_cgi')


def main():
    data = open(sys.argv[1], 'rb').read()
    first, last = int(sys.argv[2], 0), int(sys.argv[3], 0)
    phoff, = struct.unpack_from('<I', data, 0x1c)
    _pe, pn = struct.unpack_from('<HH', data, 0x2a)
    segs = [struct.unpack_from('<8I', data, phoff + i * 32) for i in range(pn)]

    def off(va):
        return next((o + va - v for t, o, v, _p, fs, _m, _f, _a in segs if t == 1 and v <= va < v + fs), None)

    for va in range(first, last, 4):   # entries are 8 bytes but not 8-byte aligned (0x2235c, 0x22364, ...)
        o = off(va)
        if o is None:
            continue
        fn, namep = struct.unpack_from('<II', data, o)
        no = off(namep)
        raw = data[no:no + 40].split(b'\0', 1)[0] if no is not None else b''
        name = raw.decode('ascii', 'replace') if 0 < len(raw) < 40 else None
        if name in WANTED:
            print('%#x: { handler = %#x, name = "%s" }' % (va, fn, name))


if __name__ == '__main__':
    main()
