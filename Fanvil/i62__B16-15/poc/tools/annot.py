#!/usr/bin/env python3
"""Annotate an llvm-objdump Thumb listing of a stripped ARM ELF with PC-relative string operands.

llvm-objdump prints `ldr rX, [pc, #N]  @ 0xLIT` and a following `add rX, pc`; for PIE code built with
-fPIE/short text the literal is a *negative* displacement, so the string address is
(LIT_value + addr(add) + 4) mod 2^32.  This script reads the literal from the ELF file and, when the
target lies in .rodata, appends the C string (or the hex value) to both instructions.

usage: annot.py <elf> <listing.txt> [--range START END]
"""
import re, struct, sys

def cstr(buf, off):
    end = buf.find(b'\0', off)
    if end < 0 or end - off > 300:
        return None
    s = buf[off:end]
    if not s or any((c < 0x20 or c > 0x7e) and c not in (9, 10) for c in s):
        return None
    return s.decode('ascii')

def main():
    elf, listing = sys.argv[1], sys.argv[2]
    rng = None
    if '--range' in sys.argv:
        a = sys.argv.index('--range')
        rng = (int(sys.argv[a + 1], 0), int(sys.argv[a + 2], 0))
    buf = open(elf, 'rb').read()
    # file offset of LOAD segment 0 is 0 and vaddr 0 for these .so files; read program headers to be safe
    phoff, phentsize, phnum = struct.unpack_from('<I', buf, 28)[0], struct.unpack_from('<H', buf, 42)[0], struct.unpack_from('<H', buf, 44)[0]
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
    out = []
    lines = open(listing, errors='replace').read().split('\n')
    pending = {}   # reg -> (lit_va)
    for i, l in enumerate(lines):
        m = re.match(r'^\s*([0-9a-f]+):\s+(ldr[a-z.]*)\s+(r\d+), \[pc, #(-?0x[0-9a-f]+|-?\d+)\]\s+@ 0x([0-9a-f]+)', l)
        if m:
            pending[m.group(3)] = int(m.group(5), 16)
            l = l.split(' @ imm')[0]
            out.append(l); continue
        m = re.match(r'^\s*([0-9a-f]+):\s+add(?:\.w)?\s+(r\d+), pc', l)
        if m and m.group(2) in pending:
            lit = pending.pop(m.group(2))
            val = u32(lit)
            tgt = (val + int(m.group(1), 16) + 4) & 0xffffffff
            s = cstr(buf, tgt) if rng is None or True else None
            note = ' -> 0x%x %r' % (tgt, s) if s is not None else ' -> 0x%x' % tgt
            l = l.split(' @ imm')[0] + note
            out.append(l); continue
        out.append(l.split(' @ imm')[0])
    # drop literal-pool decode noise: keep lines only
    print('\n'.join(out))

main()
