#!/usr/bin/env python3
"""Scratch helper for nos (ARM BE8 ELF with symbols): symbol lookup, string search, disassembly.

usage: nostool.py <elf> sym NAME [NAME...]
       nostool.py <elf> str  REGEX [REGEX...]        (print vaddr of each matching NUL-terminated string)
       nostool.py <elf> dis  ADDR [END]              (ADDR may be a symbol name; END defaults to addr+0x100)
       nostool.py <elf> callers TARGET [TARGET...]   (BL/BLX in .text whose target is TARGET (symbol or addr))
"""
import re, struct, sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN

path, cmd = sys.argv[1], sys.argv[2]
f = open(path, 'rb')
elf = ELFFile(f)
segs = [s for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']


def vaddr_to_off(va):
    for s in segs:
        if s['p_vaddr'] <= va < s['p_vaddr'] + s['p_filesz']:
            return va - s['p_vaddr'] + s['p_offset']
    raise ValueError('vaddr %#x not mapped' % va)


def read(va, n):
    f.seek(vaddr_to_off(va))
    return f.read(n)


def symbols():
    st = elf.get_section_by_name('.symtab')
    out = {}
    for sym in st.iter_symbols():
        if sym['st_info']['type'] == 'STT_FUNC' and sym['st_shndx'] != 'SHN_UNDEF':
            out.setdefault(sym.name, (sym['st_value'], sym['st_size']))
    return out


def resolve(tok, syms):
    try:
        return int(tok, 0)
    except ValueError:
        if tok in syms:
            return syms[tok][0]
    raise SystemExit('unknown symbol %s' % tok)


md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
if cmd == 'sym':
    syms = symbols()
    for n in sys.argv[3:]:
        pat = re.compile(n)
        hits = [(k, v) for k, v in syms.items() if pat.search(k)]
        for k, v in sorted(hits, key=lambda kv: kv[1][0])[:60]:
            print('%-52s %#010x size %d' % (k, v[0], v[1]))
        if not hits:
            print('%-52s (no function symbol)' % n)
elif cmd == 'str':
    text = elf.get_section_by_name('.text')
    f.seek(0)
    data = f.read()
    for rx in sys.argv[3:]:
        pat = re.compile(rb'[\x20-\x7e]{0,80}' + rx.encode() + rb'[\x20-\x7e]{0,80}')
        n = 0
        for m in pat.finditer(data):
            off = m.start()
            # find the start of the NUL-terminated string
            st = data.rfind(b'\0', 0, off) + 1
            en = data.find(b'\0', m.end())
            if en - st > 300:
                continue
            sec = next((s for s in elf.iter_sections() if s['sh_type'] != 'SHT_NOBITS' and s['sh_offset'] <= st < s['sh_offset'] + s['sh_size']), None)
            va = st - sec['sh_offset'] + sec['sh_addr'] if sec else None
            print('%-28s @ %s  %r' % (rx, ('%#010x' % va) if va is not None else '-', data[st:en][:120]))
            n += 1
            if n >= 12:
                print('%-28s ... (more)' % rx)
                break
elif cmd == 'dis':
    syms = symbols()
    addr = resolve(sys.argv[3], syms)
    size = syms.get(sys.argv[3], (0, 0))[1] if not sys.argv[3].startswith('0x') else 0
    end = resolve(sys.argv[4], syms) if len(sys.argv) > 4 else addr + (size or 0x100)
    code = read(addr, end - addr)
    for i in md.disasm(code, addr):
        extra = ''
        m = re.match(r'(bl|blx|b)(eq|ne|cs|cc|mi|pl|vs|vc|hi|ls|ge|lt|gt|le|al)? (#?0x[0-9a-f]+)', '%s%s %s' % (i.mnemonic, '', i.op_str))
        tgt = None
        try:
            tgt = int(i.op_str.lstrip('#'), 16) if i.mnemonic.startswith(('bl', 'b')) and i.op_str.startswith('#') else None
        except ValueError:
            tgt = None
        if tgt is not None:
            name = next((k for k, v in syms.items() if v[0] == tgt and k), None)
            if name:
                extra = '   ; <%s>' % name[:48]
        m = re.match(r'(\w+), \[pc, #(0x[0-9a-f]+)\]', i.op_str)
        if m and i.mnemonic == 'ldr':
            lit = ((i.address + 8) & ~3) + int(m.group(2), 16)
            try:
                w = struct.unpack('>I', read(lit, 4))[0]
                s = read(w, 80).split(b'\0', 1)[0]
                if len(s) >= 3 and all(32 <= c < 127 for c in s):
                    extra += '   ; %s=%#x -> %r' % (m.group(1), w, s.decode()[:56])
                else:
                    extra += '   ; %s=%#x' % (m.group(1), w)
            except Exception as e:
                pass
        print('%08x  %04x %04x   %-8s %-36s%s' % (i.address, struct.unpack_from('<H', code, i.address - addr)[0], struct.unpack_from('<H', code, i.address - addr + 2)[0], i.mnemonic, i.op_str, extra))
elif cmd == 'callers':
    syms = symbols()
    text = elf.get_section_by_name('.text')
    tg = {resolve(t, syms): t for t in sys.argv[3:]}
    code = text.data()
    base = text['sh_addr']
    for off in range(0, len(code) - 3, 4):
        w = struct.unpack_from('<I', code, off)[0]
        if w >> 24 == 0xeb:
            imm = w & 0xffffff
            if imm & 0x800000:
                imm -= 0x1000000
            t = base + off + 8 + imm * 4
            if t in tg:
                k = max([v for v in syms.values() if v[0] <= base + off < v[0] + v[1]] or [(0, 0)], key=lambda v: v[0])
                fn = next((n for n, v in syms.items() if v == k and v[0]), '?')
                print('%08x  bl %#x  in %s+0x%x  -> %s' % (base + off, t, fn, base + off - k[0], tg[t]))
