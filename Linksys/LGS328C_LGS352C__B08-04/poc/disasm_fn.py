#!/usr/bin/env python3
"""Minimal MIPS32 disassembly helper for the unstripped-dynsym Mercury.snos (read-only).

Usage: python3 -I disasm_fn.py <rootfs> <func_name|[start_hex,end_hex]> [max_lines]

Annotates each instruction with
  * the PLT symbol for `jal <plt stub>` (stub order == .rel.plt order, 16 bytes per stub)
  * the C string referenced by a `lui reg, hi` + `addiu reg, reg, lo` pair
  * the internal function name for `jal <.dynsym FUNC address>`
Uses llvm-objdump (no Python disassembler is needed) and the file's own symbol tables.
"""
import os
import re
import struct
import subprocess
import sys


def cstr(b, off, maxlen=300):
    end = b.find(b'\0', off, off + maxlen)
    return b[off:end if end >= 0 else off + maxlen].decode('latin1')


def main():
    rf, what = sys.argv[1], sys.argv[2]
    limit = int(sys.argv[3]) if len(sys.argv) > 3 else 700
    path = os.path.join(rf, 'bin', 'Mercury.snos')
    b = open(path, 'rb').read()
    phoff = struct.unpack('>I', b[28:32])[0]
    phentsize, phnum = struct.unpack('>HH', b[42:46])
    segs = []
    for i in range(phnum):
        p = b[phoff + i * phentsize: phoff + (i + 1) * phentsize]
        typ, off, va, _, fsz = struct.unpack('>IIIII', p[:20])
        if typ == 1:
            segs.append((va, off, fsz))
    shoff = struct.unpack('>I', b[32:36])[0]
    shentsize, shnum, shstrndx = struct.unpack('>HHH', b[46:52])
    secs = []
    for i in range(shnum):
        s = b[shoff + i * shentsize: shoff + (i + 1) * shentsize]
        secs.append(struct.unpack('>IIIIII', s[:24]))
    stro = secs[shstrndx][4]
    by = {cstr(b, stro + s[0], 64): s for s in secs}

    def v2o(va):
        for v, o, sz in segs:
            if v <= va < v + sz:
                return va - v + o
        raise ValueError(hex(va))

    def sstr(va):
        try:
            off = v2o(va)
        except ValueError:
            return None
        if not (0x2370000 <= va < 0x26f0000 or va > 0x2925000):
            return None
        s = cstr(b, off, 160)
        if len(s) >= 3 and all(32 <= ord(c) < 127 or c in '\n\t' for c in s):
            return s
        return None

    ds, st = by['.dynsym'], by['.dynstr']
    funcs = {}
    for k in range(ds[5] // 16):
        nm, val, size, info = struct.unpack('>IIIB', b[ds[4] + 16 * k: ds[4] + 16 * k + 13])
        if nm and (info & 0xf) == 2:
            funcs[val] = cstr(b, st[4] + nm, 128)
    rp = by['.rel.plt']
    plt_syms = [cstr(b, st[4] + struct.unpack('>I', b[rp[4] + 8 * k + 4: rp[4] + 8 * k + 8])[0], 128)
                for k in range(rp[5] // 8)]
    plt_base = by['.plt'][3]

    def plt_name(a):
        i = (a - plt_base - 32) // 16
        if a >= plt_base + 32 and 0 <= i < len(plt_syms):
            return plt_syms[i]
        return None

    if '.' in what or what.startswith('0x'):
        lo, hi = [int(x, 16) for x in what.replace('0x', '').split(':')]
    else:
        cands = [(v, s) for v, s in funcs.items() if s == what]
        if not cands:
            cands = [(v, s) for v, s in funcs.items() if what in s]
            print('candidates:', ' '.join('0x%x %s' % c for c in cands[:40]))
            return
        lo = cands[0][0]
        hi = lo + max(sz for v, sz in [(v, struct.unpack('>I', b[ds[4] + 16 * k + 8: ds[4] + 16 * k + 12])[0])
                                       for k in range(ds[5] // 16)
                                       if struct.unpack('>I', b[ds[4] + 16 * k: ds[4] + 16 * k + 4])[0] == lo] or [0])
    print('# %s  0x%08x-0x%08x (%d bytes)' % (what, lo, hi, hi - lo))
    out = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', '--start-address=0x%x' % lo,
                          '--stop-address=0x%x' % hi, path], capture_output=True, text=True).stdout
    his = {}
    n = 0
    for line in out.splitlines()[3:]:
        m = re.match(r'\s*([0-9a-f]+):\s+(.*)$', line)
        if not m:
            continue
        va = int(m.group(1), 16)
        ins = re.sub(r'\s*<[^>]*>', '', m.group(2)).strip()
        note = ''
        m1 = re.match(r'lui\s+\$(\w+),\s*(0x[0-9a-f]+)', ins)
        if m1:
            his[m1.group(1)] = (int(m1.group(2), 16), va)
        m2 = re.match(r'(addiu|ori)\s+\$(\w+),\s*\$(\w+),\s*(-?0x[0-9a-f]+|-?\d+)', ins)
        if m2 and m2.group(2) == m2.group(3) and m2.group(3) in his and va - his[m2.group(3)][1] <= 24:
            imm = int(m2.group(4), 16) if m2.group(4).startswith(('0x', '-0x')) else int(m2.group(4))
            imm = imm - 0x10000 if imm >= 0x8000 else imm
            s = sstr((his[m2.group(3)][0] << 16) + imm)
            if s:
                note = '   ; "%s"' % s.replace('\n', '\\n')
        m3 = re.match(r'jal\s+(0x[0-9a-f]+)', ins)
        if m3:
            t = int(m3.group(1), 16)
            if t in funcs:
                note = '   ; %s' % funcs[t]
            else:
                pn = plt_name(t)
                if pn:
                    note = '   ; PLT %s' % pn
        print('%08x:  %-34s%s' % (va, ins, note))
        n += 1
        if n >= limit:
            print('... truncated at %d lines' % limit)
            break


if __name__ == '__main__':
    main()
