#!/usr/bin/env python3
"""Annotated capstone listing for the MIPS32LE (o32, uClibc) vendor binaries of B10-04.

Resolves dynsym names for jal/j/bal targets, GOT-relative loads (gp-relative; global GOT
entries map to dynsym via DT_MIPS_LOCAL_GOTNO / DT_MIPS_GOTSYM), and lui/addiu(address) pairs
(string / symbol at the computed address). Addresses are computed in Python, not by hand.

usage: mdis.py <elf> <symbol|0xADDR> [size_bytes]
"""
import struct, sys
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from capstone.mips import (MIPS_OP_IMM, MIPS_OP_REG, MIPS_OP_MEM, MIPS_REG_GP, MIPS_REG_RA,
                           MIPS_REG_ZERO, MIPS_REG_A0, MIPS_REG_A1, MIPS_REG_A2, MIPS_REG_A3)

class ELF:
    def __init__(self, path):
        self.data = open(path, 'rb').read()
        d = self.data
        assert d[:4] == b'\x7fELF' and d[4] == 1 and d[5] == 1
        (self.e_type, self.e_machine, _, self.e_entry, self.e_phoff, self.e_shoff, _, _,
         self.e_phentsize, self.e_phnum, self.e_shentsize, self.e_shnum, self.e_shstrndx) = struct.unpack_from('<HHIIIIIHHHHHH', d, 16)
        self.ph = [struct.unpack_from('<IIIIIIII', d, self.e_phoff + i * self.e_phentsize) for i in range(self.e_phnum)]
        sh = [struct.unpack_from('<IIIIIIIIII', d, self.e_shoff + i * self.e_shentsize) for i in range(self.e_shnum)]
        st = sh[self.e_shstrndx]
        def nm(off, taboff): return d[taboff + off:].split(b'\0', 1)[0].decode('latin1')
        self.sections = {nm(s[0], st[4]): dict(addr=s[3], off=s[4], size=s[5], type=s[1]) for s in sh}
        dyn = self.sections['.dynamic']
        self.dynamic = {}
        p = dyn['off']
        while True:
            tag, val = struct.unpack_from('<Ii', d, p); p += 8
            if tag == 0: break
            self.dynamic[tag] = val
        # dynsym
        ds = self.sections['.dynsym']; stb = self.sections['.dynstr']
        self.syms = []
        for i in range(ds['size'] // 16):
            name, value, size, info, other, shndx = struct.unpack_from('<IIIBBH', d, ds['off'] + i * 16)
            self.syms.append((nm(name, stb['off']), value, size, info, shndx))
        self.by_addr = {}
        for i, (name, value, size, info, shndx) in enumerate(self.syms):
            if value and name:
                self.by_addr.setdefault(value, (name, size))
        self.pltgot = self.dynamic[3] & 0xffffffff
        self.local_gotno = self.dynamic.get(0x7000000a, 0)
        self.gotsym = self.dynamic.get(0x70000013, 0)
        self.gp = None
        for name, value, size, info, shndx in self.syms:
            if name == '_gp': self.gp = value

    def off(self, va):
        for p in self.ph:
            if p[0] == 1 and p[2] <= va < p[2] + p[4]:   # ELF32: type, offset, vaddr, paddr, filesz
                return va - p[2] + p[1]
        return None

    def u32(self, va):
        o = self.off(va)
        return struct.unpack_from('<I', self.data, o)[0] if o is not None else None

    def cstr(self, va, maxlen=120):
        o = self.off(va)
        if o is None: return None
        e = self.data.find(b'\0', o, o + maxlen)
        if e < 0: return None
        b = self.data[o:e]
        if len(b) == 0: return None
        try: s = b.decode('ascii')
        except UnicodeDecodeError: return None
        return s

    def sym(self, va):
        # exact or containing function symbol
        if va in self.by_addr:
            return self.by_addr[va][0]
        best = None
        for name, value, size, info, shndx in self.syms:
            if value <= va < value + size and size > 0:
                best = '+'.join([name, '0x%x' % (va - value)])
        return best

    def got(self, slot):
        idx = (slot - self.pltgot) // 4
        if (slot - self.pltgot) % 4: return None
        if idx >= self.local_gotno:
            si = idx - self.local_gotno + self.gotsym
            if si < len(self.syms) and self.syms[si][0]:
                return self.syms[si][0]
        w = self.u32(slot)
        if w is None: return None
        s = self.sym(w)
        if s: return '->' + s
        return '->0x%x' % w


def listing(elf, va, size, out=sys.stdout):
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    md.detail = True
    code = elf.data[elf.off(va): elf.off(va) + size]
    regs = {}
    lines = []
    for ins in md.disasm(code, va):
        note = ''
        ops = ins.operands
        m = ins.mnemonic
        if m in ('lui',) and len(ops) == 2:
            regs[ops[0].reg] = ops[1].imm << 16
        elif m in ('addiu', 'ori') and len(ops) == 3 and ops[2].type == MIPS_OP_IMM:
            base = ops[1].reg
            if base in regs:
                v = regs[base] + (ops[2].imm if m == 'addiu' else ops[2].imm)
                v &= 0xffffffff
                regs[ops[0].reg] = v
                note = annot(elf, v, ins.reg_name(ops[0].reg))
            elif ops[1].reg == MIPS_REG_GP:
                v = (elf.gp + ops[2].imm) & 0xffffffff
                regs[ops[0].reg] = v
                note = 'gp%s0x%x=0x%x' % ('+' if ops[2].imm >= 0 else '-', abs(ops[2].imm), v)
                s = elf.sym(v)
                if s: note += ' ' + s
        elif m in ('addu', 'or') and len(ops) == 3:
            src = [r for r in (ops[1].reg, ops[2].reg) if r in regs]
            if len(src) == 1:
                regs[ops[0].reg] = regs[src[0]]
                note = annot(elf, regs[src[0]], ins.reg_name(ops[0].reg))
        elif m in ('lw', 'sw', 'lb', 'lbu', 'sb', 'lh', 'lhu', 'sh') and len(ops) == 2 and ops[1].type == MIPS_OP_MEM:
            base = ops[1].mem.base
            disp = ops[1].mem.disp
            if base == MIPS_REG_GP:
                slot = (elf.gp + disp) & 0xffffffff
                g = elf.got(slot)
                note = 'GOT[0x%x]=%s' % (slot, g)
                if g and g.startswith('->0x'):
                    regs[ops[0].reg] = int(g[2:], 16)
            elif base in regs:
                v = (regs[base] + disp) & 0xffffffff
                note = annot(elf, v, 'ptr')
                if base != MIPS_REG_ZERO and ops[0].reg != MIPS_REG_ZERO:
                    pass
        elif m in ('jal', 'j') and ops and ops[0].type == MIPS_OP_IMM:
            t = ops[0].imm << 2 if m == 'jal' else ops[0].imm
            note = elf.sym(t) or ''
            if m == 'jal' and not note:
                note = '0x%x' % t
        elif m in ('bal', 'b', 'beq', 'bne', 'beqz', 'bnez', 'bgez', 'bltz', 'blez', 'bgtz', 'bgezal', 'bltzal') and ops and ops[-1].type == MIPS_OP_IMM:
            note = 'loc_%x' % ops[-1].imm
        lines.append((ins.address, ins.bytes.hex(), '%-8s %s' % (m, ins.op_str), note))
    for a, b, txt, note in lines:
        out.write('%08x  %s  %-40s%s%s\n' % (a, b, txt, (' ; ' + note) if note else '', '  <== ' if False else ''))
    out.flush()


def annot(elf, v, regname):
    s = elf.sym(v)
    c = elf.cstr(v)
    parts = []
    if s: parts.append(s)
    if c is not None and len(c) >= 2 and all(32 <= ord(ch) < 127 or ch in '\r\n\t' for ch in c):
        parts.append('"%s"' % c.replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t'))
    w = elf.u32(v)
    if not parts and w is not None:
        parts.append('0x%x' % v)
        ws = elf.sym(w)
        if ws: parts.append('(word=%s)' % ws)
    return '%s=0x%x %s' % (regname, v, ' '.join(parts)) if parts else ''


if __name__ == '__main__':
    elf = ELF(sys.argv[1])
    what = sys.argv[2]
    if what.startswith('0x'):
        va = int(what, 16); size = int(sys.argv[3], 0) if len(sys.argv) > 3 else 64
        nm = elf.sym(va) or what
    else:
        hit = [s for s in elf.syms if s[0] == what]
        if not hit: sys.exit('no symbol %s' % what)
        nm, va, size = hit[0][0], hit[0][1], hit[0][2]
        if len(sys.argv) > 3: size = int(sys.argv[3], 0)
    print('#### %s @0x%x size %d (file offset 0x%x)' % (nm, va, size, elf.off(va)))
    listing(elf, va, size)
