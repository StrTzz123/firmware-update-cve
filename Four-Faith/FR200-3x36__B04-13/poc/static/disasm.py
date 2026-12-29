"""Disassemble a function of a section-less MIPSel PIC ELF with capstone.
Annotates GOT loads (via relocations / GOT contents), call targets (dynsym), and string references."""
import sys, struct
from elftools.elf.elffile import ELFFile
from elftools.elf.dynamic import DynamicSegment
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
path, start, size = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 0)
e = ELFFile(open(path, 'rb')); img = open(path, 'rb').read()
def v2o(v):
    for s in e.iter_segments():
        if s['p_type'] == 'PT_LOAD' and s['p_vaddr'] <= v < s['p_vaddr'] + s['p_filesz']:
            return v - s['p_vaddr'] + s['p_offset']
def word(v):
    o = v2o(v); return struct.unpack('<I', img[o:o+4])[0] if o is not None else None
def cstr(v, n=100):
    o = v2o(v)
    if o is None: return None
    end = img.find(b'\0', o, o + n); s = img[o:end if end >= 0 else o + n]
    return s.decode('latin1') if len(s) >= 2 and all(32 <= c < 127 or c in (9, 10) for c in s) else None
dyn = [s for s in e.iter_segments() if isinstance(s, DynamicSegment)][0]
syms = {}; dsyms = list(dyn.iter_symbols())
for s in dsyms:
    if s.name: syms[s.name] = s['st_value']
# MIPS GOT scheme: GOT words with index >= DT_MIPS_GOTSYM map 1:1 onto dynsym[index]
tg = {t.entry.d_tag: t.entry.d_val for t in dyn.iter_tags() if isinstance(t.entry.d_val, int)}
GOT0, GOTSYM = tg['DT_PLTGOT'], tg['DT_MIPS_GOTSYM']
# Lazy-binding PLT: each UND dynsym carries the address of its PLT stub in st_value; a GOT slot holds that stub address at load time.
stubmap = {}
for s_ in dsyms:
    if s_.name and s_['st_shndx'] == 'SHN_UNDEF' and s_['st_value']:
        stubmap.setdefault(s_['st_value'], s_.name)
def gotname(a, w=None):
    return stubmap.get(w) if w is not None else None
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN); md.skipdata = True
code = img[v2o(start):v2o(start) + size]
# derive $gp from the standard PIC prologue lui/addiu/addu($gp,$gp,$t9)
gp = None
first = list(md.disasm(code[:16], start))
if len(first) >= 3 and first[0].mnemonic == 'lui' and first[1].mnemonic == 'addiu' and first[2].op_str.replace(' ', '') == '$gp,$gp,$t9':
    hi = int(first[0].op_str.split(',')[1], 0); lo = int(first[1].op_str.split(',')[2], 0)
    gp = ((hi << 16) + lo + start) & 0xffffffff
print('# $gp = 0x%x' % gp if gp is not None else '# gp unknown')
regs = {}
for i in md.disasm(code, start):
    ops = i.op_str.replace(' ', '').split(','); m = i.mnemonic; note = ''
    if m == 'lui' and len(ops) == 2:
        regs[ops[0]] = int(ops[1], 0) << 16
    elif m in ('addiu', 'ori', 'daddiu') and len(ops) == 3 and ops[1] in regs:
        try:
            v = int(ops[2], 0); regs[ops[0]] = (regs[ops[1]] | v) if m == 'ori' else (regs[ops[1]] + v)
            regs[ops[0]] &= 0xffffffff
        except ValueError: regs.pop(ops[0], None)
        s = cstr(regs[ops[0]])
        if s is not None: note = '   ; -> "%s"' % s
    elif m == 'lw' and len(ops) == 2 and ops[1].endswith('($gp)') and gp is not None:
        a = (gp + int(ops[1][:-5], 0)) & 0xffffffff
        w = word(a); nm = gotname(a, w)
        regs[ops[0]] = w if w is not None else 0
        note = '   ; GOT[0x%x] -> %s' % (a, nm if nm else ('0x%x' % w if w is not None else '?'))
    elif m in ('move',) and len(ops) == 2:
        if ops[1] in regs: regs[ops[0]] = regs[ops[1]]
        else: regs.pop(ops[0], None)
    elif m == 'jal' and ops and ops[0].startswith('0x'):
        note = '   ; %s' % next((n for n, a in syms.items() if a == int(ops[0], 16)), '')
    elif m == 'addu' and len(ops) == 3 and ops[1] in regs and ops[2] in regs:
        regs[ops[0]] = (regs[ops[1]] + regs[ops[2]]) & 0xffffffff
    print('%08x  %-9s %-36s%s' % (i.address, m, i.op_str, note))
