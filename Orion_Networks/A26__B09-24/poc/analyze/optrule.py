#!/usr/bin/env python3
"""dump optRuleTbl (fs file-type rule table) from nos. usage: optrule.py <elf>"""
import sys, struct
from elftools.elf.elffile import ELFFile
e = ELFFile(open(sys.argv[1], 'rb')); data = open(sys.argv[1], 'rb').read()
secs = [(seg['p_vaddr'], seg['p_filesz'], seg['p_offset']) for seg in e.iter_segments() if seg['p_type'] == 'PT_LOAD']
def rd(v, n):
    for va, sz, off in secs:
        if va <= v < va + sz: return data[v - va + off: v - va + off + n]
    return None
def u32(v): return struct.unpack('>I', rd(v, 4))[0]
def cs(v, n):
    b = rd(v, n); return b.split(b'\0')[0].decode('latin1')
syms = {s.name: s['st_value'] for s in e.get_section_by_name('.symtab').iter_symbols() if s.name}
a2s = {}
for n, v in syms.items():
    if v and n not in a2s: a2s[v] = n
# relocs for .data (R_MIPS_RELATIVE gives absolute addr = sym + addend)
rel = {}
for sec in e.iter_sections():
    if sec.header['sh_type'] in ('SHT_REL', 'SHT_RELA'):
        symtab = e.get_section(sec['sh_link'])
        for r in sec.iter_relocations():
            sym = symtab.get_symbol(r['r_info_sym']) if r['r_info_sym'] else None
            rel[r['r_offset']] = (sym.name if sym else None, sym['st_value'] if sym else 0, r['r_addend'] if 'r_addend' in r.entry else 0)
def ptr(v):
    w = u32(v)
    if w in a2s: return "%s (0x%08x)" % (a2s[w], w)
    return "0x%08x" % w
n = u32(syms['optRuleNum']); base = syms['optRuleTbl']
print("optRuleNum = %d, optRuleTbl = 0x%08x, entry size 0x1c0" % (n, base))
for i in range(n):
    r = base + i * 0x1c0
    mask = u32(r)
    print("--- rule[%d] @ 0x%08x  mask=0x%x%s%s%s%s" % (i, r, mask, " drv" if mask & 8 else "", " pd" if mask & 4 else "", " name" if mask & 2 else "", " suffix" if mask & 1 else ""))
    print("    drv=%-22r pd=%-14r name=%-12r suffix=%r" % (cs(r + 4, 0x64), cs(r + 0x68, 0x64), cs(r + 0xcc, 0x64), cs(r + 0x165, 0x5b)))
    print("    checkOpt(+0x130)=0x%02x | fileOpt: type=%d  +4=0x%x  flags8=0x%02x  hdrsize=0x%x | magic=%r @+0x78=0x%x | +0x7c=%s maxraw=0x%x readfn=%s writefn=%s" % (
        u32(r + 0x130), u32(r + 0x134), u32(r + 0x138), u32(r + 0x13c), u32(r + 0x140), cs(r + 0x148, 0x64), u32(r + 0x1ac), ptr(r + 0x1b0), u32(r + 0x1b4), ptr(r + 0x1b8), ptr(r + 0x1bc)))
    extra = rd(r + 0x144, 4)
    print("    raw +0x10..+0x14: %s ; +0x1a8: %s" % (extra.hex(), ptr(r + 0x1a8)))
