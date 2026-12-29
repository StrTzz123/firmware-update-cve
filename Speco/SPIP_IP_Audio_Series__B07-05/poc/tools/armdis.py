#!/usr/bin/env python3
"""Small capstone helper for stripped ARM ELF files.
  armdis.py <elf> dis <start_hex> <end_hex> [--thumb]   disassemble + PLT/literal annotation
  armdis.py <elf> strings <substr> [...]                VA of NUL-terminated strings containing substr
  armdis.py <elf> xref <va_hex>                         addresses of 32-bit words equal to va
  armdis.py <elf> str <va_hex>                          print C string at va
"""
import sys, struct
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile

def load(path):
    elf = ELFFile(open(path, 'rb'))
    segs = []
    for s in elf.iter_segments():
        if s['p_type'] == 'PT_LOAD':
            segs.append((s['p_vaddr'], s['p_filesz'], s['p_offset'], s.data()))
    return elf, segs

def read(segs, va, n):
    for v, sz, off, data in segs:
        if v <= va < v + sz:
            return data[va - v: va - v + n]
    return None

def cstr(segs, va, maxn=300):
    b = read(segs, va, maxn)
    if b is None:
        return None
    return b.split(b'\0')[0].decode('latin1')

def plt_map(elf):
    out = {}
    relplt = elf.get_section_by_name('.rel.plt')
    dynsym = elf.get_section_by_name('.dynsym')
    plt = elf.get_section_by_name('.plt')
    if not (relplt and dynsym and plt):
        return out
    got = {r['r_offset']: dynsym.get_symbol(r['r_info_sym']).name for r in relplt.iter_relocations()}
    base = plt['sh_addr']
    code = plt.data()
    # ARM PLT: 20-byte PLT0, then one 12-byte stub per .rel.plt entry, same order.
    names = [r['r_offset'] for r in relplt.iter_relocations()]
    for n, gotslot in enumerate(names):
        addr = base + 20 + 12 * n
        w = struct.unpack_from('<III', code, 20 + 12 * n)
        if (w[0] & 0xfffff000) == 0xe28fc000 and (w[1] & 0xfffff000) == 0xe28cc000 and (w[2] & 0xfffff000) == 0xe5bcf000:
            rot = lambda x: 2 * ((x >> 8) & 0xf)
            imm = lambda x: ((x & 0xff) >> rot(x)) | ((x & 0xff) << (32 - rot(x)) & 0xffffffff) if rot(x) else x & 0xff
            ip = (addr + 8 + imm(w[0]) + imm(w[1])) & 0xffffffff
            t = (ip + (w[2] & 0xfff)) & 0xffffffff
            if t != gotslot:
                sys.stderr.write('plt mismatch at 0x%x: 0x%x != 0x%x\n' % (addr, t, gotslot))
        out[addr] = got[gotslot]
    return out

def main():
    path, cmd = sys.argv[1], sys.argv[2]
    elf, segs = load(path)
    if cmd == 'strings':
        subs = [s.lower().encode() for s in sys.argv[3:]]
        for v, sz, off, data in segs:
            start = 0
            while True:
                i = data.find(b'\0', start)
                if i < 0:
                    break
                s = data[start:i]
                if s and any(x in s.lower() for x in subs):
                    print('0x%x  %s' % (v + start, s.decode('latin1').replace('\n', '\\n').replace('\r', '\\r')))
                start = i + 1
        return
    if cmd == 'xref':
        va = int(sys.argv[3], 16)
        for v, sz, off, data in segs:
            for o in range(0, len(data) - 3, 4):
                if struct.unpack_from('<I', data, o)[0] == va:
                    print('0x%x' % (v + o))
        return
    if cmd == 'str':
        va = int(sys.argv[3], 16)
        print(repr(cstr(segs, va)))
        return
    start = int(sys.argv[3], 16)
    end = int(sys.argv[4], 16)
    thumb = '--thumb' in sys.argv
    plt = plt_map(elf)
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
    md.detail = True
    code = read(segs, start, end - start)
    last_end = start
    for ins in md.disasm(code, start):
        last_end = ins.address + ins.size
        note = ''
        ops = ins.operands
        if ins.mnemonic.startswith('bl') and ops and ops[-1].type == 2 and ops[-1].imm in plt:
            note = '   ; <%s>' % plt[ops[-1].imm]
        elif ins.mnemonic == 'ldr' and len(ops) == 2 and ops[1].type == 3 and ops[1].mem.base == 11 and ops[1].mem.index == 0:
            addr = (ins.address + 8 + ops[1].mem.disp) & ~3
            w = read(segs, addr, 4)
            if w:
                val = struct.unpack('<I', w)[0]
                note = '   ; =0x%x' % val
                s = cstr(segs, val) if 0 < val < 0x100000 else None
                if s and len(s) > 1 and s.isprintable():
                    note += ' "%s"' % s.replace('\n', '\\n')
                if val in plt:
                    note += ' <%s>' % plt[val]
        elif ins.mnemonic[0] == 'b' and ops and ops[0].type == 2 and ops[0].imm in plt:
            note = '   ; <%s>' % plt[ops[0].imm]
        print('%08x  %-8s %-44s%s' % (ins.address, ins.mnemonic, ins.op_str, note))
    a = (last_end + 3) & ~3
    while a < end:
        w = read(segs, a, 4)
        if not w:
            break
        val = struct.unpack('<I', w)[0]
        extra = ''
        s = cstr(segs, val) if 0 < val < 0x100000 else None
        if s and len(s) > 1 and s.isprintable():
            extra = '   ; "%s"' % s.replace('\n', '\\n')
        if val in plt:
            extra += ' <%s>' % plt[val]
        print('%08x  .word 0x%08x%s' % (a, val, extra))
        a += 4

main()
