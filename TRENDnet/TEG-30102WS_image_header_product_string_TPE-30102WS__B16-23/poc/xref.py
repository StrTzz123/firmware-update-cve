#!/usr/bin/env python3
"""Call-graph helper for the stripped MIPS32r2 LE switch_app (read-only).

usage: python -I xref.py <switch_app> <addr|symbol> [...]
 - prints the dynsym function containing each address (or the symbol's st_value),
 - lists every call site that targets it: direct jal/j/bal and indirect
   `lw $t9, off($gp); jalr $t9` through the GOT (symbol resolved via relocations).
"""
import sys, bisect
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

path = sys.argv[1]
elf = ELFFile(open(path, 'rb'))
sec = elf.get_section_by_name('.text')
taddr, tdata = sec['sh_addr'], sec.data()

funcs = {}
for s in elf.get_section_by_name('.dynsym').iter_symbols():
    if s['st_info']['type'] == 'STT_FUNC' and s['st_value']:
        funcs[s['st_value']] = (s.name, s['st_size'])
faddr = sorted(funcs)

def owner(a):
    i = bisect.bisect_right(faddr, a) - 1
    if i < 0:
        return '?', a
    st = faddr[i]
    name, size = funcs[st]
    if a < st + size:
        return name, a - st
    return name + '+>', a - st

# virtual address -> bytes (PT_LOAD), so GOT entries can be read straight from the file
import struct
loads = [(s['p_vaddr'], s.data()) for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']

def u32(va):
    for base, data in loads:
        if base <= va < base + len(data) - 3:
            return struct.unpack_from('<I', data, va - base)[0]
    return None

targets = []
for t in sys.argv[2:]:
    if t.isdigit() or t.startswith('0x'):
        targets.append(int(t, 0))
    else:
        hits = [a for a, (n, _) in funcs.items() if n == t]
        if not hits:
            print('no dynsym function named', t)
            continue
        targets.append(hits[0])

md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
calls = {}
for ins in md.disasm(tdata, taddr):
    m, o = ins.mnemonic, ins.op_str
    tgt = None
    if m in ('jal', 'j'):
        tgt = int(o.split()[0].split(' <')[0], 0)
    elif m in ('bal', 'bgezal'):
        off = int(o.split()[0].split(' <')[0], 0)
        tgt = (ins.address + 4 + (off << 2)) & 0xffffffff
    elif m == 'lw' and o.startswith('$t9,') and o.endswith('($gp)'):
        off = int(o.split(',')[1].split('(')[0], 0)
        slot = (0x1157af0 + off) & 0xffffffff
        # the executable is non-PIE and binds eagerly: a .got entry holds the
        # absolute address of the target function (no JUMP_SLOT relocations).
        val = u32(slot)
        if val is not None and val in funcs:
            tgt = val
    if tgt is not None:
        calls.setdefault(tgt, []).append((ins.address, m))

for t in targets:
    n, d = owner(t)
    print('== 0x%x  %s+0x%x  (size 0x%x)' % (t, n, d, funcs.get(t, ('', 0))[1]))
    for a, m in calls.get(t, []):
        cn, cd = owner(a)
        print('   %-5s at 0x%x  in %s+0x%x' % (m, a, cn, cd))
