#!/usr/bin/env python3
"""xref callers of functions (direct jal + GOT-indirect via $gp). usage: xref.py <elf> name1 name2 ..."""
import sys, struct, bisect
from elftools.elf.elffile import ELFFile
import capstone
e = ELFFile(open(sys.argv[1], 'rb')); data = open(sys.argv[1], 'rb').read()
funcs = []; byname = {}
for s in e.get_section_by_name('.symtab').iter_symbols():
    if s['st_info']['type'] == 'STT_FUNC' and s['st_value'] and s.name:
        funcs.append((s['st_value'], s['st_size'], s.name)); byname.setdefault(s.name, s['st_value'])
funcs.sort(); starts = [f[0] for f in funcs]
for s in e.get_section_by_name('.symtab').iter_symbols():
    if s['st_value'] and s.name: byname.setdefault(s.name, s['st_value'])
def owner(a):
    i = bisect.bisect_right(starts, a) - 1
    while i >= 0:
        v, sz, n = funcs[i]
        if v <= a < v + max(sz, 4): return n
        i -= 1
    return '?'
gp = byname['_gp']
segs = [(seg['p_vaddr'], seg['p_filesz'], seg['p_offset']) for seg in e.iter_segments() if seg['p_type'] == 'PT_LOAD']
def v2o(v):
    for va, sz, off in segs:
        if va <= v < va + sz: return v - va + off
def u32(v): return struct.unpack('>I', data[v2o(v):v2o(v)+4])[0]
text = e.get_section_by_name('.text'); tstart, tsize, toff = text['sh_addr'], text['sh_size'], text['sh_offset']
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 | capstone.CS_MODE_BIG_ENDIAN)
insns = list(md.disasm(data[toff:toff+tsize], tstart))
targets = {byname[n]: n for n in sys.argv[2:] if n in byname}
missing = [n for n in sys.argv[2:] if n not in byname]
if missing: print("no such funcs:", missing)
# GOT slots holding target addresses
got = e.get_section_by_name('.got'); slot = {}
for off in range(0, got['sh_size'], 4):
    v = got['sh_addr'] + off; w = u32(v)
    if w in targets: slot[v] = w
res = {n: {'direct': [], 'got': []} for n in targets.values()}
for ins in insns:
    if ins.mnemonic == 'jal':
        t = int(ins.op_str, 0)
        if t in targets: res[targets[t]]['direct'].append(ins.address)
    elif ins.mnemonic == 'lw' and ins.op_str.endswith('($gp)'):
        os_ = ins.op_str.split('(')[0].split(',')[1].strip(); o = int(os_, 0) if os_ else 0
        g = (gp + o) & 0xffffffff
        if g in slot: res[targets[slot[g]]]['got'].append(ins.address)
for n, r in res.items():
    print("== %s @ 0x%08x : direct jal x%d, GOT slots %s, got-indirect x%d" % (n, byname[n], len(r['direct']), ['0x%08x' % s for s in slot if slot[s] == byname[n]], len(r['got'])))
    seen = {}
    for kind in ('direct', 'got'):
        for a in r[kind]:
            seen.setdefault(owner(a), []).append((kind, a))
    for fn, lst in sorted(seen.items()):
        print("   <- %-40s %s" % (fn, ' '.join('%s@0x%x' % (k[0], a) for k, a in lst)))
