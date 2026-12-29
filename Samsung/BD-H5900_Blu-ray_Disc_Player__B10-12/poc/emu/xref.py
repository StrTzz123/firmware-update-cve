#!/usr/bin/env python3
"""Find C strings in the stripped bdpprog ELF and the Thumb literal-pool loads that reference them.

usage: python -I xref.py <elf> <string> [<string> ...]

For every occurrence of <string> (as a C string start): its vaddr, then every 4-byte little-endian
word in a loaded segment equal to that vaddr (literal pool / data pointer) and the Thumb
`ldr rX,[pc,#imm]` instructions (16-bit 0x4x00 family and 32-bit T2 ldr.w literal) whose literal is that word.
"""
import struct
import sys

b = open(sys.argv[1], "rb").read()
phoff, phentsize, phnum = struct.unpack_from("<I", b, 28)[0], struct.unpack_from("<H", b, 42)[0], struct.unpack_from("<H", b, 44)[0]
segs = [(p[2], p[1], p[4], p[5]) for p in (struct.unpack_from("<8I", b, phoff + i * phentsize) for i in range(phnum)) if p[0] == 1]


def off2va(o):
    for v, of, fs, ms in segs:
        if of <= o < of + fs:
            return v + o - of
    return None


def va2off(va):
    for v, of, fs, ms in segs:
        if v <= va < v + fs:
            return of + va - v
    return None


def find_all(tag):
    out, p = [], 0
    while True:
        p = b.find(tag, p)
        if p < 0:
            return out
        out.append(p)
        p += 1


for s in sys.argv[2:]:
    raw = s.encode()
    print(f"=== {s!r}")
    for o in find_all(raw):
        # accept only whole C strings (preceded by NUL or non-printable)
        if o > 0 and 32 <= b[o - 1] < 127:
            continue
        va = off2va(o)
        if va is None:
            continue
        end = b.index(b"\0", o)
        full = b[o:end].decode('latin1')
        print(f"string vaddr 0x{va:x} (file 0x{o:x}): {full!r}")
        pat = struct.pack("<I", va)
        p = 0
        while True:
            p = b.find(pat, p)
            if p < 0:
                break
            lva = off2va(p)
            if lva is not None and lva % 4 == 0:
                users = []
                # 16-bit T1 `ldr rX,[pc,#imm8*4]`: 0100 1 Rt iiiiiiii ; literal = align4(ins+4)+imm
                base = va2off(max(0, lva - 0x400))
                for q in range(max(0, p - 0x400), p):
                    ins_va = off2va(q)
                    if ins_va is None or ins_va % 2:
                        continue
                    h = struct.unpack_from("<H", b, q)[0]
                    if 0x4800 <= h < 0x4C00 and ((ins_va + 4) & ~3) + (h & 0xFF) * 4 == lva:
                        users.append(f"T1  ldr r{h >> 8 & 7},[pc,#0x{(h & 0xFF) * 4:x}] @ 0x{ins_va:x}")
                    # 32-bit T2 `ldr.w rX,[pc,#imm12]`: 1111 1000 1101 1111 : Rt imm12  (F8DF)
                    h2 = struct.unpack_from("<H", b, q + 2)[0] if q + 3 < len(b) else 0
                    if h == 0xF8DF and ((ins_va + 4) & ~3) + (h2 & 0xFFF) == lva:
                        users.append(f"T2  ldr.w r{h2 >> 12},[pc,#0x{h2 & 0xFFF:x}] @ 0x{ins_va:x}")
                print(f"  pointer @ 0x{lva:x} (file 0x{p:x})  <- {users}")
            p += 1
