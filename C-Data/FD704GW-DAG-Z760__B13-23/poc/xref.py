"""Tiny ARM ELF xref helper (capstone + pyelftools), read-only on the binary.

usage: xref.py <elf> str <substring>     -> string offsets (file off / vaddr)
       xref.py <elf> refs <vaddr_hex>...  -> code addresses that load the literal holding vaddr
       xref.py <elf> dis <vaddr_hex> [n]  -> disassemble n instructions (default 40)
"""
import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile
from elftools.elf.relocation import RelocationSection

path, cmd = sys.argv[1], sys.argv[2]
f = open(path, 'rb'); data = f.read(); f.seek(0)
elf = ELFFile(f)
segs = [(s['p_vaddr'], s['p_offset'], s['p_filesz']) for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']
def off2va(o):
    for v, fo, sz in segs:
        if fo <= o < fo + sz: return v + o - fo
def va2off(a):
    for v, fo, sz in segs:
        if v <= a < v + sz: return fo + a - v
def va2bytes(a, n):
    o = va2off(a); return data[o:o+n]
# PLT map
plt = {}
symtab = None
for s in elf.iter_sections():
    if s.header['sh_type'] in ('SHT_DYNSYM', 'SHT_SYMTAB'): symtab = symtab or s
for s in elf.iter_sections():
    if isinstance(s, RelocationSection) and s.header['sh_info']:
        dst = elf.get_section(s.header['sh_info'])
        if dst.header['sh_type'] == 'SHT_PROGBITS' and 'plt' in dst.name:
            base = dst.header['sh_addr']
            ents = dst.header['sh_entsize'] or 12
            n = dst.header['sh_size'] // ents
            for i, r in enumerate(s.iter_relocations()):
                nm = symtab.get_symbol(r['r_info_sym']).name
                stub = base + 20 + i * 12
                plt[stub] = nm
                plt.setdefault(nm, stub)
md = Cs(CS_ARCH_ARM, CS_MODE_ARM); md.detail = False
def dis(a, n=40):
    code = va2bytes(a, n * 4 + 8)
    last = None
    for ins in md.disasm(code, a):
        note = ''
        if ins.mnemonic.startswith('ldr') and '[pc, #' in ins.op_str:
            imm = int(ins.op_str.split('[pc, #')[1].rstrip(']'), 0)
            lit = (ins.address + 8 + imm) & ~3
            b = va2bytes(lit, 4)
            if b and len(b) == 4:
                w = struct.unpack('<I', b)[0]
                note = '  ; [%#x]=%#x' % (lit, w)
                o = va2off(w)
                if o is not None:
                    s = data[o:o + 80].split(b'\0')[0]
                    if s and all(32 <= c < 127 or c in (9, 10) for c in s): note += ' "%s"' % s.decode()
        if ins.mnemonic in ('bl', 'b', 'blx') and ins.op_str.startswith('#'):
            t = int(ins.op_str[1:], 0)
            if t in plt: note = '  ; <%s>' % plt[t]
        print('%08x  %-8s %s%s' % (ins.address, ins.mnemonic, ins.op_str, note))
        last = ins.address
        if ins.mnemonic in ('pop', 'ldm', 'bx') and 'pc' in ins.op_str: break
    return last
if cmd == 'str':
    for pat in sys.argv[3:]:
        p = pat.encode(); i = data.find(p)
        while i != -1:
            s = data.rfind(b'\0', 0, i) + 1; e = data.find(b'\0', i)
            va = off2va(i)
            print('fileoff=%#x va=%s  %r' % (i, ('%#x' % va) if va is not None else '-', data[s:e][:100]))
            i = data.find(p, i + 1)
elif cmd == 'plt':
    for a, nm in sorted((a, nm) for a, nm in plt.items() if isinstance(a, int)):
        if isinstance(a, int) and a < 0x20000: print('%#x %s' % (a, nm))
elif cmd == 'refs':
    targets = [int(t, 16) for t in sys.argv[3:]]
    for t in targets:
        w = struct.pack('<I', t); i = data.find(w)
        while i != -1:
            va = off2va(i)
            if va is not None:
                print('literal for %#x at va=%#x' % (t, va))
                # find ldr rX,[pc,#imm] resolving to va
                for v, fo, sz in segs:
                    code = data[fo:fo + sz]
                    for j in range(0, len(code) - 3, 4):
                        ins = struct.unpack('<I', code[j:j + 4])[0]
                        if ins >> 16 == 0xe59f:  # ldr rX,[pc,#imm]
                            imm = ins & 0xfff; lit = (v + j + 8 + imm) & ~3
                            if lit == va: print('   ref at %#x' % (v + j))
            i = data.find(w, i + 1)
elif cmd == 'dis':
    a = int(sys.argv[3], 16); n = int(sys.argv[4]) if len(sys.argv) > 4 else 40
    dis(a, n)
