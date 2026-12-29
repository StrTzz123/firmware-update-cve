#!/usr/bin/env python3
"""MIPS32 BE disassembler with symbol/GOT/string annotation.
usage: dis.py <elf> <starthex> <endhex|+size>"""
import sys, struct, re
from elftools.elf.elffile import ELFFile
import capstone
path = sys.argv[1]
f = open(path, 'rb'); e = ELFFile(f)
data = open(path, 'rb').read()
syms = {}; addr2sym = {}
st = e.get_section_by_name('.symtab')
for s in st.iter_symbols():
    if s.name and s['st_value']:
        syms[s.name] = s['st_value']
        if s['st_value'] not in addr2sym or s['st_info']['type'] == 'STT_FUNC':
            addr2sym.setdefault(s['st_value'], s.name)
            if s['st_info']['type'] == 'STT_FUNC': addr2sym[s['st_value']] = s.name
gp = syms.get('_gp', 0)
secs = []
for seg in e.iter_segments():
    if seg['p_type'] == 'PT_LOAD':
        secs.append((seg['p_vaddr'], seg['p_filesz'], seg['p_offset']))
def v2o(v):
    for va, sz, off in secs:
        if va <= v < va + sz: return v - va + off
    return None
def word(v):
    o = v2o(v)
    return struct.unpack('>I', data[o:o+4])[0] if o is not None else None
def cstr(v, maxlen=80):
    o = v2o(v)
    if o is None: return None
    end = data.find(b'\0', o, o + maxlen)
    if end <= o: return None
    b = data[o:end]
    if all(9 <= c < 127 for c in b):
        return b.decode('latin1').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')
    return None
start = int(sys.argv[2], 16)
if sys.argv[3].startswith('+'): end = start + int(sys.argv[3][1:], 0)
else: end = int(sys.argv[3], 16)
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 | capstone.CS_MODE_BIG_ENDIAN)
md.detail = False
reg_hi = {}
out = []
for ins in md.disasm(data[v2o(start):v2o(start) + (end - start)], start):
    m, ops = ins.mnemonic, ins.op_str
    note = ''
    parts = [p.strip() for p in ops.split(',')]
    # invalidate tracked lui values when a register is (re)written
    if m not in ('lui',) and parts and parts[0] in reg_hi:
        reg_hi.pop(parts[0], None)
    try:
        if m in ('jal', 'j') and parts:
            t = int(parts[0], 0)
            note = syms.get(t, addr2sym.get(t, '')) or ''
            if note and m == 'jal': note = '-> ' + note + (' (PLT/GOT)' if 'plt' in note.lower() or 'stub' in note.lower() else '')
        elif m == 'lui' and len(parts) == 2:
            reg_hi[parts[0]] = int(parts[1], 0)
        elif m in ('addiu', 'addu', 'ori') and len(parts) == 3 and parts[1] in reg_hi:
            imm = int(parts[2], 0)
            if m == 'addiu' and imm >= 0x8000: imm -= 0x10000
            v = ((reg_hi[parts[1]] << 16) + imm) & 0xffffffff
            s = syms.get(v) or addr2sym.get(v)
            cs = cstr(v)
            note = '=> 0x%08x' % v + (' (%s)' % s if s else '') + (' "%s"' % cs if cs else '')
            w = word(v)
            if w is not None and (w in addr2sym): note += ' [word -> %s]' % addr2sym[w]
            if parts[0] == parts[1]: reg_hi.pop(parts[0], None)
        elif m in ('lw', 'lbu', 'lb', 'lhu') and len(parts) == 2 and parts[1].endswith('($gp)'):
            off = int(parts[1].split('(')[0], 0)
            v = (gp + off) & 0xffffffff
            w = word(v)
            note = 'GOT[0x%08x]' % v + (' -> %s' % (syms.get(w) or addr2sym.get(w) or '') if w is not None else '')
        elif m in ('lw', 'addiu', 'addu') and len(parts) >= 2 and '(' in parts[-1]:
            base, off = parts[-1].split('(')
            off = int(base, 0) if base else 0
            breg = off = parts[-1]
            mm = re.match(r'(-?\w+)?\((\$\w+)\)', breg)
            o = int(mm.group(1), 0) if mm.group(1) else 0
            br = mm.group(2)
            if br in reg_hi:
                v = ((reg_hi[br] << 16) + o) & 0xffffffff
                s = syms.get(v) or addr2sym.get(v); cs = cstr(v)
                note = '=> 0x%08x' % v + (' (%s)' % s if s else '') + (' "%s"' % cs if cs else '')
    except Exception as ex:
        note = '?' + str(ex)
    out.append("%08x:  %-8s %-36s %s" % (ins.address, m, ops, note))
print("\n".join(out))
