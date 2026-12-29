#!/usr/bin/env python
"""ARM disassembler helper (capstone + pyelftools) with symbol / string annotation.

usage: dis.py <elf> <func-name | 0xADDR> [max-bytes]
Prints "VA: bytes  mnemonic operands   ; annotation".
Annotation resolves: bl/b targets to symbol names, pc-relative literal loads to their
value (and to a C string when the value points into .rodata), PLT stubs to import names.
"""
import sys, struct, bisect
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN
from capstone import arm as A

path, target = sys.argv[1], sys.argv[2]
maxbytes = int(sys.argv[3], 0) if len(sys.argv) > 3 else None
f = ELFFile(open(path, 'rb'))
data = open(path, 'rb').read()

syms = {}      # addr -> (name, size, type)
objs = []
imports = {}   # plt stub addr -> name
for sec in f.iter_sections():
    if sec.header['sh_type'] in ('SHT_SYMTAB', 'SHT_DYNSYM'):
        for s in sec.iter_symbols():
            v = s['st_value']; n = s.name; t = s['st_info']['type']
            if not n or v == 0: continue
            if t == 'STT_FUNC':
                if v not in syms or s['st_size'] > syms[v][1]: syms[v] = (n, s['st_size'], t)
            elif t == 'STT_OBJECT':
                objs.append((v, s['st_size'], n))
    if sec.header['sh_type'] == 'SHT_REL' and sec.name == '.rel.plt':
        dynsym = f.get_section_by_name('.dynsym')
        for r in sec.iter_relocations():
            imports[r['r_offset']] = dynsym.get_symbol(r['r_info_sym']).name
plt = f.get_section_by_name('.plt')
if plt is not None:
    # decode real stubs with capstone: add ip, pc, #a ; add ip, ip, #b ; ldr pc, [ip, #c]!
    pmd = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN); pmd.detail = True
    stubs = {}
    ins = list(pmd.disasm(data[plt['sh_offset']:plt['sh_offset'] + plt['sh_size']], plt['sh_addr']))
    for k in range(len(ins) - 2):
        i1, i2, i3 = ins[k], ins[k + 1], ins[k + 2]
        if i1.mnemonic == 'add' and i1.op_str.startswith('ip, pc, #') and i2.mnemonic == 'add' and i2.op_str.startswith('ip, ip, #') and i3.mnemonic == 'ldr' and i3.op_str.startswith('pc, [ip, #') and i3.op_str.endswith(']!'):
            got_addr = (i1.address + 8) + i1.operands[2].imm + i2.operands[2].imm + i3.operands[1].mem.disp
            stubs[i1.address] = imports.get(got_addr, 'got_0x%x' % got_addr)
    imports = stubs

def va2off(va):
    for seg in f.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_vaddr'] <= va < seg['p_vaddr'] + seg['p_filesz']:
            return va - seg['p_vaddr'] + seg['p_offset']
    return None

def read(va, n):
    o = va2off(va)
    return data[o:o + n] if o is not None else None

def cstr(va, maxlen=120):
    b = read(va, maxlen)
    if not b: return None
    b = b.split(b'\0')[0]
    if len(b) < 2: return None
    try: s = b.decode('ascii')
    except Exception: return None
    if all(32 <= ord(c) < 127 or c in '\n\r\t' for c in s): return s
    return None

def symname(a):
    if a in imports: return imports[a] + '@plt'
    if a in syms: return syms[a][0]
    return None

if target.startswith('0x'):
    start = int(target, 0); size = maxbytes or 0x200; name = 'sub_%x' % start
else:
    cands = [(v, s) for v, (n, s, t) in syms.items() if n == target]
    if not cands: sys.exit('symbol not found: ' + target)
    cands.sort(key=lambda x: -x[1])
    start, size = cands[0]; name = target
    if maxbytes: size = maxbytes
code = read(start, size)
md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
md.skipdata = True
print('; %s  VA 0x%06x  size %d (0x%x)  file offset 0x%x' % (name, start, size, size, va2off(start)))
for ins in md.disasm(code, start):
    note = []
    m = ins.mnemonic; op = ins.op_str
    if m in ('bl', 'blx') and op.startswith('#0x'):
        t = int(op[1:], 16)
        n = symname(t)
        if n: note.append('-> ' + n)
    elif m in ('b', 'b.w', 'bne', 'beq', 'bgt', 'blt', 'bge', 'ble', 'bhi', 'bls', 'bcc', 'bcs', 'bpl', 'bmi', 'cbz', 'cbnz') and op.startswith('#0x'):
        t = int(op.split(',')[0][1:], 16)
        n = symname(t)
        if n: note.append('-> ' + n)
    if m.startswith('ldr') and '[pc,' in op.replace(' ', ''):
        try:
            # compute literal address: Align(PC,4) + imm
            imm = int(op.split('#')[1].rstrip(']'), 0) if '#' in op else 0
            lit = ((ins.address + 8) & ~3) + imm
            w = read(lit, 4)
            if w and len(w) == 4:
                v = struct.unpack('<I', w)[0]
                note.append('; [0x%x]=0x%x' % (lit, v))
                n = symname(v)
                if n: note.append(n)
                s = cstr(v)
                if s is not None: note.append('"%s"' % s.replace('\n', '\\n'))
                else:
                    for ov, osz, on in objs:
                        if ov <= v < ov + osz: note.append(on + '+0x%x' % (v - ov)); break
        except Exception as e:
            note.append('; literal? ' + repr(e))
    if m == 'add' and 'pc' in op:
        try:
            imm = int(op.split('#')[1], 0)
            v = ((ins.address + 8) & ~3) + imm
            s = cstr(v); n = symname(v)
            if n: note.append(n)
            if s is not None: note.append('"%s"' % s.replace('\n', '\\n'))
        except Exception: pass
    print('%06x: %-12s %-8s %-40s %s' % (ins.address, ins.bytes.hex(), m, op, '  '.join(note)))
