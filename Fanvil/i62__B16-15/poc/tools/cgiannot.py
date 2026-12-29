#!/usr/bin/env python3
"""B16-15 scratch: annotate an llvm-objdump Thumb listing with rodata strings (abs literals, movw/movt, pc-relative)."""
import re
import struct
import sys


def main():
    elf, listing = sys.argv[1], sys.argv[2]
    buf = open(elf, 'rb').read()
    phoff = struct.unpack_from('<I', buf, 28)[0]
    phentsize, phnum = struct.unpack_from('<HH', buf, 42)
    segs = []
    for i in range(phnum):
        p_type, p_offset, p_vaddr, _, p_filesz, _, _, _ = struct.unpack_from('<8I', buf, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz))

    def u32(va):
        for v, o, n in segs:
            if v <= va <= v + n - 4:
                return struct.unpack_from('<I', buf, o + va - v)[0]
        return None

    def cstr(va):
        for v, o, n in segs:
            if v <= va < v + n:
                off = o + va - v
                end = buf.find(b'\0', off)
                if end < 0 or end - off > 200 or end == off:
                    return None
                s = buf[off:end]
                if any((c < 0x20 or c > 0x7e) and c not in (9, 10) for c in s):
                    return None
                return s.decode('ascii')
        return None

    lines = open(listing, errors='replace').read().split('\n')
    # pass 1: movw/movt pairs -> absolute address (non-PIE executable)
    absval = {}
    prev = None
    for l in lines:
        m = re.match(r'^\s*([0-9a-f]+):\s+movw\s+(r\d), #(0x[0-9a-f]+)', l)
        if m:
            prev = (m.group(2), int(m.group(3), 16))
            continue
        m = re.match(r'^\s*([0-9a-f]+):\s+movt\s+(r\d), #(0x[0-9a-f]+)', l)
        if m and prev and prev[0] == m.group(2):
            absval[m.group(1)] = (prev[1] & 0xffff) | (int(m.group(3), 16) << 16)
        prev = None
    out = []
    for k, l in enumerate(lines):
        m = re.match(r'^\s*([0-9a-f]+):\s+(.*)$', l)
        if m:
            ins = m.group(2)
            if m.group(1) in absval and 'movt' in ins:
                v = absval[m.group(1)]
                s = cstr(v)
                l += "   ; == %08x %s" % (v, repr(s) if s else '')
            mm = re.search(r'@ (0x[0-9a-f]+)', ins)
            if mm and ins.startswith('ldr'):
                val = u32(int(mm.group(1), 16))
                if val is not None:
                    s = cstr(val)
                    if s:
                        l += "   ; -> %08x %r" % (val, s)
        out.append(l)
    print('\n'.join(out))


main()
