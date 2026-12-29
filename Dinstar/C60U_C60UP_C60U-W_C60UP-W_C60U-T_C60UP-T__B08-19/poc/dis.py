#!/usr/bin/env python3
"""Capstone disassembler for the stripped ARM/Thumb ELF /basic/bin/upgrader (B08-19).

usage: dis.py <elf> <start_va> <end_va> [--arm]
 - PLT stubs are resolved to imported symbol names (ARM long-branch PLT layout)
 - PC-relative string references (`ldr rX,[pc,#n]` + `add rX,pc`) are annotated
 - local callees are named from the .rodata string that follows their
   first logging call when known (none here: binary is stripped except exports)
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from elftools.elf.elffile import ELFFile


class Img:
    def __init__(self, path):
        self.data = open(path, 'rb').read()
        self.elf = ELFFile(open(path, 'rb'))
        self.segs = [(s['p_vaddr'], s['p_filesz'], s['p_offset'])
                     for s in self.elf.iter_segments() if s['p_type'] == 'PT_LOAD']

    def off(self, va):
        for v, fsz, off in self.segs:
            if v <= va < v + fsz:
                return off + (va - v)
        return None

    def read(self, va, n):
        o = self.off(va)
        return None if o is None else self.data[o:o + n]

    def u32(self, va):
        b = self.read(va, 4)
        return None if not b or len(b) < 4 else struct.unpack('<I', b)[0]

    def cstr(self, va, maxn=100):
        b = self.read(va, maxn)
        if not b:
            return None
        b = b.split(b'\0')[0]
        if not b:
            return ''
        try:
            s = b.decode('ascii')
        except UnicodeDecodeError:
            return None
        return s if all(32 <= ord(c) < 127 or c in '\n\t' for c in s) else None


def plt_names(img):
    elf = img.elf
    rel, dynsym, plt = (elf.get_section_by_name(n) for n in ('.rel.plt', '.dynsym', '.plt'))
    names = {}
    if not (rel is not None and plt is not None):
        return names

    def armimm(w):
        imm8, rot = w & 0xFF, (w >> 8) & 0xF
        return ((imm8 >> (2 * rot)) | (imm8 << (32 - 2 * rot))) & 0xFFFFFFFF if rot else imm8

    base = plt['sh_addr']
    for i in range((plt['sh_size'] - 20) // 12 + 1):
        va = base + 20 + 12 * i
        code = img.read(va, 12)
        if not code or len(code) < 12:
            break
        w0, w1, w2 = struct.unpack('<III', code)
        if (w0 & 0xFFFFF000) == 0xE28FC000 and (w1 & 0xFFFFF000) == 0xE28CC000 \
                and (w2 & 0xFFFFF000) == 0xE5BCF000:
            gaddr = (va + 8 + armimm(w0) + armimm(w1) + (w2 & 0xFFF)) & 0xFFFFFFFF
            for r in rel.iter_relocations():
                if r['r_offset'] == gaddr:
                    names[va] = dynsym.get_symbol(r['r_info_sym']).name
                    break
    return names


def main():
    path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    arm = '--arm' in sys.argv
    img = Img(path)
    names = plt_names(img)
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM if arm else CS_MODE_THUMB)
    md.detail = True
    lit = {}
    code = img.read(start, end - start)
    for ins in md.disasm(code, start):
        line = '0x%05x: %-10s %s' % (ins.address, ins.mnemonic, ins.op_str)
        ops = ins.operands
        mn = ins.mnemonic.split('.')[0]
        if mn in ('bl', 'blx', 'b') and ops and ops[0].type == 2:
            t = ops[0].imm
            if t in names:
                line += '    ; -> %s' % names[t]
            elif t & 1 and (t & ~1) in names:
                line += '    ; -> %s' % names[t & ~1]
        if mn.startswith('ldr') and len(ops) == 2 and ops[1].type == 3 and ops[0].type == 1:
            m = ops[1].mem
            if ins.reg_name(m.base) == 'pc' and m.index == 0:
                pcval = (ins.address + (8 if arm else 4)) & ~3
                addr = pcval + m.disp
                w = img.u32(addr)
                if w is not None:
                    s = img.cstr(w)
                    line += '    ; [%x]=%08x%s' % (addr, w, ' "%s"' % s if s else '')
                    lit[ins.reg_name(ops[0].reg)] = w
        if mn == 'add' and 2 <= len(ops) <= 3 and ops[0].type == 1 \
                and ops[-1].type == 1 and ins.reg_name(ops[-1].reg) == 'pc':
            rn = ins.reg_name(ops[0].reg)
            src = ins.reg_name(ops[1].reg) if len(ops) == 3 else rn
            if src in lit:
                va = (lit[src] + ins.address + (8 if arm else 4)) & 0xFFFFFFFF
                s = img.cstr(va)
                line += '    ; => %x%s' % (va, ' "%s"' % s if s else '')
                if len(ops) == 3:
                    lit[rn] = va
                else:
                    lit[rn] = va
        print(line)


if __name__ == '__main__':
    main()
