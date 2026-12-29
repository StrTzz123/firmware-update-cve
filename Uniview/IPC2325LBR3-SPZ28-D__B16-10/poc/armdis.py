#!/usr/bin/env python3
"""ARM/Thumb evidence helpers for stripped vendor binaries (capstone, stdlib).

usage:
  python3 -I armdis.py dis  <elf> <vaddr> <size> [thumb|arm]     linear disassembly; literal-pool
                                                                 loads and movw/movt pairs resolved to the
                                                                 addressed string
  python3 -I armdis.py xref <elf> <code_lo> <code_hi> <vaddr>...  code references to an address
                                                                 (movw/movt pairs, literal pools, ADR, B/BL)

vaddr <-> file offset follows the PT_LOAD segments of the ELF.
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from capstone.arm import ARM_REG_PC


def load(path):
    d = open(path, 'rb').read()
    assert d[:4] == b'\x7fELF'
    phoff, = struct.unpack_from('<I', d, 28)
    phentsize, phnum = struct.unpack_from('<HH', d, 42)
    segs = []
    for i in range(phnum):
        typ, off, va, pa, fsz, msz, fl, al = struct.unpack_from('<8I', d, phoff + i * phentsize)
        if typ == 1:
            segs.append((off, va, fsz))
    return d, segs


def v2o(segs, va):
    for off, sva, fsz in segs:
        if sva <= va < sva + fsz:
            return off + va - sva
    return None


def cstr(d, off, n=90):
    end = d.find(b'\0', off, off + n)
    s = d[off:end if end >= 0 else off + n]
    return s if s and all(32 <= c < 127 for c in s) else None


def annotate(d, segs, tgt):
    fo = v2o(segs, tgt)
    if fo is None or fo + 4 > len(d):
        return ''
    s = cstr(d, fo)
    if s:
        return '    ; -> %08x "%s"' % (tgt, s.decode())
    w, = struct.unpack_from('<I', d, fo)
    return '    ; -> %08x (%#x)' % (tgt, w)


def movw(d, p):
    hw1, hw2 = struct.unpack_from('<HH', d, p)
    if hw1 & 0xFBF0 == 0xF240 and hw2 & 0x8000 == 0:
        return hw2 >> 8 & 0xF, (hw1 & 0xF) << 12 | (hw1 >> 10 & 1) << 11 | (hw2 >> 12 & 7) << 8 | (hw2 & 0xFF)
    return None


def movt(d, p):
    hw1, hw2 = struct.unpack_from('<HH', d, p)
    if hw1 & 0xFBF0 == 0xF2C0 and hw2 & 0x8000 == 0:
        return hw2 >> 8 & 0xF, ((hw1 & 0xF) << 12 | (hw1 >> 10 & 1) << 11 | (hw2 >> 12 & 7) << 8 | (hw2 & 0xFF)) << 16
    return None


def dis(path, va, size, mode):
    """Linear sweep (resynchronising after undecodable data); resolves pc-relative literals and
    movw/movt address pairs to the addressed string."""
    d, segs = load(path)
    o = v2o(segs, va)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if mode == 'thumb' else CS_MODE_ARM)
    md.detail = True
    out = []
    low = {}
    pos, end = o, o + size
    stream = []
    while pos < end:
        chunk = list(md.disasm(d[pos:end], va + pos - o))
        if not chunk:
            stream.append(('%08x  .short   0x%04x' % (va + pos - o, struct.unpack_from('<H', d, pos)[0]), None))
            pos += 2
            continue
        stream.extend((None, i) for i in chunk)
        pos = v2o(segs, chunk[-1].address) + chunk[-1].size
    for text, ins in stream:
        if text:
            out.append(text)
            continue
        line = '%08x  %-8s %s' % (ins.address, ins.mnemonic, ins.op_str)
        if mode == 'thumb':
            p = v2o(segs, ins.address)
            m = movw(d, p)
            if m:
                low[m[0]] = m[1]
            else:
                t = movt(d, p)
                if t and t[0] in low:
                    line += annotate(d, segs, t[1] | low.pop(t[0]))
        else:
            for op in ins.operands:
                if op.type == 2 and op.mem.base == ARM_REG_PC:
                    tgt = (ins.address + 8) & ~3
                    tgt += op.mem.disp
                    line += annotate(d, segs, tgt)
        out.append(line)
    return out


def xref(path, lo, hi, targets):
    d, segs = load(path)
    res = {t: [] for t in targets}
    tset = set(targets)
    for off, sva, fsz in segs:                                   # literal pools holding the target
        for p in range(off, off + fsz - 3, 4):
            w, = struct.unpack_from('<I', d, p)
            if w in tset:
                res[w].append(('literal-pool word at', '%08x' % (sva + p - off)))
    pools = {t: {int(a, 16) for k, a in res[t] if k == 'literal-pool word at'} for t in targets}
    olo, ohi = v2o(segs, lo), v2o(segs, hi)
    low = {}
    for p in range(olo, ohi - 1, 2):
        va = lo + p - olo
        hw, = struct.unpack_from('<H', d, p)
        m = movw(d, p)
        if m:
            low[m[0]] = (m[1], va)          # valid only until the next movt on that register
            continue
        t = movt(d, p)
        if t and t[0] in low and va - low[t[0]][1] <= 16:
            lo_val, lo_va = low.pop(t[0])
            tgt = t[1] | lo_val
            if tgt in tset:
                res[tgt].append(('movw/movt', '%08x-%08x' % (lo_va, va)))
        if (hw & 0xF800) == 0x4800:                              # T1: ldr rT, [pc, #imm8*4]
            tgt = ((va + 4) & ~3) + (hw & 0xFF) * 4
            if tgt in tset:
                res[tgt].append(('ldr(literal)', '%08x' % va))
        if (hw & 0xF800) == 0xA000 and (hw >> 5 & 7) == 7:       # ADR rD, pc+4+imm8 (T1 add)
            tgt = va + 4 + (hw & 0xFF)
            if tgt in tset:
                res[tgt].append(('adr', '%08x' % va))
        if (hw & 0xF800) == 0xF000 and p + 4 <= ohi:             # B.W (T4) / BL (T1)
            hw2, = struct.unpack_from('<H', d, p + 2)
            if (hw2 & 0xD000) in (0xD000, 0x9000):
                S = hw >> 10 & 1
                s = (S << 24) | ((1 ^ (hw2 >> 13 & 1) ^ S) << 23) | ((1 ^ (hw2 >> 11 & 1) ^ S) << 22) \
                    | ((hw & 0x3FF) << 12) | ((hw2 & 0x7FF) << 1)
                if S:
                    s -= 1 << 25
                tgt = va + 4 + s
                if tgt in tset:
                    res[tgt].append(('BL' if hw2 & 0x1000 else 'B.W', '%08x' % va))
        if p + 4 <= ohi and (va & 3) == 0:                       # ARM B/BL
            w, = struct.unpack_from('<I', d, p)
            if w >> 24 in (0xEA, 0xEB):
                imm = w & 0xFFFFFF
                if imm & 0x800000:
                    imm -= 1 << 24
                tgt = va + 8 + imm * 4
                if tgt in tset:
                    res[tgt].append(('BL(arm)' if w >> 24 == 0xEB else 'B(arm)', '%08x' % va))
    for tg in targets:
        seen = []
        for r in res[tg]:
            if r not in seen:
                seen.append(r)
                print('%08x  %-22s %s' % (tg, r[0], r[1]))
    return res


if __name__ == '__main__':
    if sys.argv[1] == 'dis':
        for l in dis(sys.argv[2], int(sys.argv[3], 0), int(sys.argv[4], 0), sys.argv[5] if len(sys.argv) > 5 else 'thumb'):
            print(l)
    else:
        a = [int(x, 0) for x in sys.argv[3:]]
        xref(sys.argv[2], a[0], a[1], a[2:])
