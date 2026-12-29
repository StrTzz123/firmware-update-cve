#!/usr/bin/env python3
"""Annotated capstone disassembly of a stripped MIPS LE uClibc ELF.

 * `lw $r, off($gp)`            -> name of the dynamic symbol in that GOT slot, or the
                                  link-time value stored in the slot (data base pointers)
 * `jalr $t9`                   -> resolved callee when $t9 was loaded from a PLT slot
 * `addiu/ori $x, $base, imm`   -> when $base holds a known pointer: target address + the
                                  NUL-terminated string living there (if printable)

usage: adis.py <elf> <start_va> <end_va>
"""
import struct, sys
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
d = open(path, 'rb').read()

def u16(o): return struct.unpack_from('<H', d, o)[0]
def u32(o): return struct.unpack_from('<I', d, o)[0]

phoff, shoff = u32(28), u32(32)
phentsize, phnum, shentsize, shnum, shstrndx = u16(42), u16(44), u16(46), u16(48), u16(50)
loads = []
for i in range(phnum):
    typ, off, va, pa, fsz, msz, fl, al = struct.unpack_from('<8I', d, phoff + i * phentsize)
    if typ == 1:
        loads.append((va, off, fsz))

def v2o(va):
    for sva, off, fsz in loads:
        if sva <= va < sva + fsz:
            return off + va - sva
    return None

shs = [struct.unpack_from('<10I', d, shoff + i * shentsize) for i in range(shnum)]
strtab_off = shs[shstrndx][4]
def cstr(o, base=0):
    e = d.index(b'\0', base + o)
    return d[base + o:e].decode('latin1')
S = {}
for name, typ, fl, va, off, size, link, info, al, entsz in shs:
    S[cstr(name, strtab_off)] = (typ, va, off, size, link, entsz)

# dynamic symbol table + relocations -> GOT slot map
got = {}
if '.dynsym' in S and '.dynstr' in S:
    _, dsva, dsoff, dssize, _, dsent = S['.dynsym']
    _, _, stroff, strsize, _, _ = S['.dynstr']
    def symname(idx):
        if idx == 0:
            return None
        nm = u32(dsoff + idx * dsent)
        return cstr(nm, stroff)
    for rn in ('.rel.dyn', '.rel.plt', '.rela.dyn', '.rela.plt'):
        if rn not in S:
            continue
        _, _, roff, rsize, _, rent = S[rn]
        for k in range(0, rsize, rent):
            if 'rela' in rn:
                r_off, info, add = struct.unpack_from('<IIi', d, roff + k)
            else:
                r_off, info = struct.unpack_from('<II', d, roff + k)
            got[r_off] = symname(info >> 8)
if '_GLOBAL_OFFSET_TABLE_' in S:
    va = S['_GLOBAL_OFFSET_TABLE_'][1]
    got.setdefault(va, '_GLOBAL_OFFSET_TABLE_')
gp = S.get('_GLOBAL_OFFSET_TABLE_', (0, 0))[1]

# .MIPS.stubs lazy stubs: lw t9,off(gp); move t7,ra; jr t9; addiu t8,zero,<dynsym index>
stub_names = {}
if '.MIPS.stubs' in S and '.dynsym' in S:
    sva, soff, ssize = S['.MIPS.stubs'][1], S['.MIPS.stubs'][2], S['.MIPS.stubs'][3]
    dsva, dsoff, dssize, dsent = S['.dynsym'][1], S['.dynsym'][2], S['.dynsym'][3], S['.dynsym'][5]
    stro = S['.dynstr'][2]
    for k in range(0, ssize, 16):
        w = struct.unpack_from('<4I', d, soff + k)
        if w[0] >> 16 != 0x8f99 or w[3] >> 16 != 0x2418:
            continue
        idx = w[3] & 0xffff
        n = u32(dsoff + idx * dsent)
        e = d.index(b'\0', stro + n)
        stub_names[sva + k] = d[stro + n:e].decode('latin1')
    print('; %d lazy stubs decoded' % len(stub_names), file=sys.stderr)

plt_names = {}
for rn, ent in (('.rel.plt', 8), ('.rela.plt', 12)):
    if rn in S and '.plt' in S:
        _, _, roff, rsize, _, _ = S[rn]
        base, psz, n = S['.plt'][1], S['.plt'][5] or 16, 0
        for k in range(0, rsize, ent):
            if 'rela' in rn:
                r_off, info, add = struct.unpack_from('<IIi', d, roff + k)
            else:
                r_off, info = struct.unpack_from('<II', d, roff + k)
            nm = got.get(r_off)
            if nm:
                plt_names[base + n * psz] = nm
            n += 1

def gotinfo(slot):
    nm = got.get(slot)
    o = v2o(slot)
    val = u32(o) if o is not None else None
    return nm, val

def string_at(va, maxlen=70):
    o = v2o(va)
    if o is None or o >= len(d):
        return None
    e = o
    while e < len(d) and e - o < maxlen and 32 <= d[e] < 127:
        e += 1
    if e < len(d) and d[e] == 0 and e > o:
        return d[o:e].decode('latin1')
    return None

md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md.skipdata = True
o = v2o(start)
# uClibc PIC prologue: lui $gp, hi ; addiu $gp, $gp, lo ; addu $gp, $gp, $t9   ($t9 = function address)
_md0 = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
first = list(_md0.disasm(d[o:o + 12], start))
if len(first) == 3 and first[0].mnemonic == 'lui' and first[1].mnemonic == 'addiu' and first[2].mnemonic == 'addu' \
        and first[0].op_str.startswith('$gp,') and first[2].op_str.startswith('$gp, $gp,'):
    hi = int(first[0].op_str.split(',')[1], 0); lo = int(first[1].op_str.split(',')[2], 0)
    if lo >= 0x8000:
        lo -= 0x10000
    gp2 = (hi << 16) + lo + start
    print('; prologue $gp = 0x%x (symbol _GLOBAL_OFFSET_TABLE_ = 0x%x)' % (gp2, gp), file=sys.stderr)
    gp = gp2
regs = {}       # reg -> ('ptr', value) | ('gp', offs) | ('sym', name)
last_jalr_src = None
for ins in md.disasm(d[o:o + (end - start)], start):
    note = ''
    mn, ops = ins.mnemonic, [p.strip() for p in ins.op_str.split(',')]
    try:
        if mn == 'lw' and len(ops) == 2 and ops[1].endswith('($gp)'):
            off = int(ops[1].split('(')[0], 0)
            slot = gp + off
            nm, val = gotinfo(slot)
            if nm:
                regs[ops[0]] = ('sym', nm); note = '-> %s' % nm
            elif val is not None and val in plt_names:
                regs[ops[0]] = ('sym', plt_names[val]); note = '-> plt %s' % plt_names[val]
            elif val is not None and val in stub_names:
                regs[ops[0]] = ('sym', stub_names[val]); note = '-> %s' % stub_names[val]
            elif val is not None:
                regs[ops[0]] = ('ptr', val); note = '-> [0x%x] = 0x%x %s' % (slot, val, string_at(val) and repr(string_at(val)) or '')
        elif mn == 'lw' and len(ops) == 2 and '(' in ops[1] and not ops[1].endswith('($gp)'):
            reg, imm = ops[1].split('(')
            reg = reg.strip(')')
            if reg in regs and regs[reg][0] == 'ptr':
                addr = regs[reg][1] + int(imm or '0', 0)
                oo = v2o(addr)
                if oo is not None:
                    val = u32(oo)
                    st = string_at(val)
                    regs[ops[0]] = ('ptr', val)
                    note = '-> [0x%x] = 0x%x%s' % (addr, val, (' %r' % st) if st else '')
        elif mn in ('addiu', 'ori') and len(ops) == 3 and ops[1] in regs and regs[ops[1]][0] == 'ptr':
            imm = int(ops[2], 0)
            if mn == 'ori' and imm >= 0x8000:
                imm -= 0x10000
            tgt = regs[ops[1]][1] + imm
            regs[ops[0]] = ('ptr', tgt)
            s = string_at(tgt)
            note = '-> 0x%x%s' % (tgt, (' %r' % s) if s else '')
        elif mn == 'move' and len(ops) == 2 and ops[1] in regs:
            regs[ops[0]] = regs[ops[1]]
        elif mn == 'jalr' and ops[0] in regs and regs[ops[0]][0] == 'sym':
            note = '-> %s()' % regs[ops[0]][1]
    except (ValueError, IndexError):
        pass
    print('0x%08x: %-8s %-30s %s' % (ins.address, mn, ins.op_str, note))
