#!/usr/bin/env python3
"""Annotated ARM disassembly for a stripped PIC ELF (libmoros.so, vaddr == file offset).

Resolves: PLT call targets (names from .rel.plt), PC-relative literal pools, and GOT loads
(`ldr rX, [sl, #imm]`, GOT base = first .got address) to the C string they point at.

usage: python3 -I dis.py <elf> <start_hex> <end_hex>
"""
import struct, sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
data = open(path, 'rb').read()
elf = ELFFile(open(path, 'rb'))
segs = [(s['p_vaddr'], s['p_offset'], s['p_filesz']) for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']


def v2o(v):
    for va, off, sz in segs:
        if va <= v < va + sz:
            return off + (v - va)
    return None


def u32(v):
    o = v2o(v)
    return struct.unpack('<I', data[o:o + 4])[0] if o is not None and o + 4 <= len(data) else None


def cstr(v, maxn=200):
    o = v2o(v)
    if o is None:
        return None
    e = data.find(b'\0', o, o + maxn)
    if e < 0:
        return None
    s = data[o:e]
    if s and all(32 <= c < 127 for c in s):
        return s.decode('latin1')
    return None


# PLT stub -> symbol name
plt = {}
sec = elf.get_section_by_name('.plt')
if sec is not None:
    a = sec['sh_addr']
    for i in range(0, sec['sh_size'] - 11, 4):
        w0, w1, w2 = u32(a + i), u32(a + i + 4), u32(a + i + 8)
        # add ip, pc, #i8 ror (2*rot) ; add ip, ip, #... ; ldr pc, [ip, #imm]!
        if (w0 & 0xfffff000) == 0xe28fc000 and (w1 & 0xfffff000) == 0xe28cc000 and (w2 & 0xfffff000) == 0xe5bcf000:
            k0 = ((w0 & 0xf00) >> 8) * 2
            k1 = ((w1 & 0xf00) >> 8) * 2
            i0 = ((w0 & 0xff) << (32 - k0) | (w0 & 0xff) >> k0) & 0xffffffff if k0 else w0 & 0xff
            i1 = ((w1 & 0xff) << (32 - k1) | (w1 & 0xff) >> k1) & 0xffffffff if k1 else w1 & 0xff
            got = (a + i + 8 + i0 + i1 + (w2 & 0xfff)) & 0xffffffff
            plt[a + i] = got
rel_names = {}
for s in elf.iter_sections():
    if isinstance(s, RelocationSection):
        symtab = elf.get_section(s['sh_link'])
        for r in s.iter_relocations():
            sym = symtab.get_symbol(r['r_info_sym']) if r['r_info_sym'] else None
            rel_names[r['r_offset']] = sym.name if sym is not None else ''
gotbase = elf.get_section_by_name('.got')['sh_addr'] if elf.get_section_by_name('.got') else 0

REGS = {}
md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
md.detail = True
o = v2o(start)
code = data[o:o + (end - start)]
print('; PLT stubs resolved: %d, got base 0x%x' % (len(plt), gotbase))
def emit(ins):
    note = []
    # crude constant tracking: GOT loads through `ldr rY, [sl, rX]` where rX holds a known small constant
    ops = ins.op_str.replace(' ', '')
    mn = ins.mnemonic
    dst = ops.split(',')[0] if ',' in ops or mn.startswith('ldr') else None
    try:
        if mn == 'mov' and ops.count(',') == 1 and '#' in ops:
            REGS[dst] = int(ops.split('#')[1], 0)
        elif mn.startswith('ldr') and '[pc,#' in ops:
            imm = ops.rsplit('#', 1)[-1].rstrip(']')
            REGS[dst] = u32((ins.address + 8 + int(imm, 0)) & ~3)
        elif mn.startswith('ldr') and ',[sl,' in ops:
            src = ops.split('[sl,')[1].rstrip(']')
            if src in REGS and REGS[src] is not None and REGS[src] < 0x10000:
                g = (gotbase + REGS[src]) & 0xffffffff
                v = u32(g)
                s = cstr(v) if v is not None else None
                note.append('GOT[+0x%x] -> 0x%x%s' % (REGS[src], v or 0, ' "%s"' % s if s else ''))
        elif mn.startswith('add') and ops.startswith(dst + ',sl,') and ops.rsplit(',', 1)[-1][1:] in REGS:
            v = REGS[ops.rsplit(',', 1)[-1][1:]]
            if v is not None:
                s = cstr((gotbase + v) & 0xffffffff)
                if s:
                    note.append('SL+0x%x=0x%x "%s"' % (v & 0xffffffff, (gotbase + v) & 0xffffffff, s))
    except Exception:
        pass
    if mn not in ('cmp', 'tst', 'str', 'strb', 'strh', 'stm', 'b', 'push') and not mn.startswith('b') and not mn.startswith('str') and not mn.startswith('stm'):
        if dst in REGS and not (mn == 'mov' or (mn.startswith('ldr') and ('[pc,' in ops or '[sl,' in ops))) and not (mn == 'add' and ops.startswith(dst + ',sl,')):
            REGS[dst] = None
    elif mn.startswith('b') and not mn.startswith('bl') and not mn.startswith('bic') and not mn.startswith('bls') and not mn.startswith('blt'):
        REGS.clear()
    m = ins.mnemonic
    ops = ins.op_str
    if m in ('bl', 'blx') and ops.startswith('#'):
        t = int(ops[1:], 16)
        if t in plt:
            note.append('<%s@plt>' % rel_names.get(plt[t], '?'))
    if m.startswith('ldr') and '[pc' in ops:
        imm = ops.split('#')[-1].rstrip(']')
        try:
            a = (ins.address + 8 + int(imm, 0)) & ~3
            v = u32(a)
            note.append('=[0x%x]=0x%x' % (a, v))
            s = cstr(v) if v is not None else None
            if s:
                note.append('"%s"' % s)
            if v is not None and v >= 0xfff00000:      # small negative literal = GOT-relative (sl + v)
                g = (gotbase + v) & 0xffffffff
                s = cstr(g)
                if s:
                    note.append('SL+0x%x=0x%x "%s"' % (v & 0xffffffff, g, s))
                else:
                    w = u32(g)
                    s2 = cstr(w) if w is not None and 0 < w < len(data) else None
                    if s2:
                        note.append('SL+0x%x=GOT[0x%x] -> "%s"' % (v & 0xffffffff, g, s2))
        except ValueError:
            pass
    if (m.startswith('ldr') or m.startswith('add')) and ('[sl, #' in ops or '[r10, #' in ops):
        imm = ops.split('#')[-1].rstrip(']')
        try:
            a = (gotbase + int(imm, 0)) & 0xffffffff
            v = u32(a)
            note.append('GOT[0x%x]=0x%x' % (a, v))
            s = cstr(v) if v is not None else None
            if s:
                note.append('"%s"' % s)
        except ValueError:
            pass
    if m.startswith('add') and ', pc, #' in ops:
        try:
            a = (ins.address + 8 + int(ops.rsplit('#', 1)[-1], 0)) & 0xffffffff
            s = cstr(a)
            note.append('=0x%x' % a)
            if s:
                note.append('"%s"' % s)
        except ValueError:
            pass
    if m == 'bl':
        t = int(ops[1:], 16)
        s = cstr(t)
        if s:
            note.append('"%s"' % s)
    print('%08x  %-8s %-44s %s' % (ins.address, m, ops, '  ; ' + ' '.join(note) if note else ''))


# capstone stops silently at the first undecodable word (literal pools): resume after it
pos = 0
while pos < len(code):
    last = start + pos
    n = 0
    for ins in md.disasm(code[pos:], last):
        last = ins.address
        n += 1
        emit(ins)
    pos = last - start + 4
    if n == 0:
        print('%08x  .word    0x%08x%s' % (last, struct.unpack('<I', data[v2o(last):v2o(last) + 4])[0],
              ('  ; "%s"' % cstr(struct.unpack('<I', data[v2o(last):v2o(last) + 4])[0])) if cstr(struct.unpack('<I', data[v2o(last):v2o(last) + 4])[0]) else ''))
