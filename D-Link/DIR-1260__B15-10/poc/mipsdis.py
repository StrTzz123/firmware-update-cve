#!/usr/bin/env python3
"""Annotated MIPS32r2 little-endian disassembler for vendor .so files (capstone).
usage: mipsdis.py <elf> <start_hex> <end_hex> [--raw]
Resolves GOT slots (lw off($gp) / lui+addiu) to dynamic symbol names and rodata strings.
"""
import sys, struct, bisect
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

def cstr(b, off):
    e = b.index(b'\0', off)
    return b[off:e].decode('latin1')

class Elf:
    def __init__(self, path):
        self.b = open(path, 'rb').read()
        b = self.b
        assert b[:4] == b'\x7fELF' and b[4] == 1 and b[5] == 1, 'need ELF32 LE'
        (self.e_type, self.e_machine, _, self.e_entry, self.e_phoff, self.e_shoff, _, _,
         self.e_phentsize, self.e_phnum, self.e_shentsize, self.e_shnum, self.e_shstrndx) = struct.unpack_from('<HHIIIIIHHHHHH', b, 16)
        self.sections = []
        for i in range(self.e_shnum):
            o = self.e_shoff + i * self.e_shentsize
            self.sections.append(struct.unpack_from('<10I', b, o))
        shstr = self.sections[self.e_shstrndx]
        self.sec = {}
        for s in self.sections:
            name = cstr(b, shstr[4] + s[0])
            self.sec[name] = s
        ds, st = self.sec['.dynsym'], self.sec['.dynstr']
        self.dynsym = []
        for i in range(ds[5] // 16):
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from('<IIIBBH', b, ds[4] + i * 16)
            self.dynsym.append((cstr(b, st[4] + st_name), st_value, st_size, st_info & 0xf))
        self.rel = {}
        for rn in ('.rel.dyn', '.rel.plt', '.rela.dyn', '.rela.plt'):
            if rn in self.sec:
                r = self.sec[rn]
                step = 8 if rn.startswith('.rel.') else 12
                for i in range(r[5] // step):
                    if step == 8:
                        r_offset, r_info = struct.unpack_from('<II', b, r[4] + i * 8)
                    else:
                        r_offset, r_info, _ = struct.unpack_from('<IIi', b, r[4] + i * 12)
                    self.rel[r_offset] = self.dynsym[r_info >> 8]
        # gp: _gp symbol or GOT + 0x7ff0
        # PIC shared object: $gp = GOT vaddr + 0x7ff0 (the _gp dynsym value is not a runtime address)
        got = self.sec.get('.got')
        self.gotaddr = got[3] if got else None
        self.gp = got[3] + 0x7ff0 if got else None
        # symbol map for function start lookup
        self.funcs = sorted((v, n, sz) for n, v, sz, t in self.dynsym if t == 2 and v)

    def vaddr_to_off(self, va):
        for i in range(self.e_phnum):
            o = self.e_phoff + i * self.e_phentsize
            p_type, p_offset, p_vaddr, _, p_filesz, _, _, _ = struct.unpack_from('<8I', self.b, o)
            if p_type == 1 and p_vaddr <= va < p_vaddr + p_filesz:
                return va - p_vaddr + p_offset
        return None

    def read32(self, va):
        off = self.vaddr_to_off(va)
        return struct.unpack_from('<I', self.b, off)[0] if off is not None else None

    def string_at(self, va):
        off = self.vaddr_to_off(va)
        if off is None:
            return None
        ro = self.sec['.rodata']
        if not (ro[3] <= va < ro[3] + ro[5]):
            return None
        e = self.b.find(b'\0', off, off + 200)
        if e < 0:
            return None
        s = self.b[off:e]
        if len(s) == 0 or any(c < 9 or (13 < c < 32) for c in s):
            return None
        return s.decode('latin1')

    def func_name(self, va):
        i = bisect.bisect_right(self.funcs, (va, '\xff', 1 << 30)) - 1
        if i >= 0:
            v, n, sz = self.funcs[i]
            if sz and v <= va < v + sz:
                return n if va == v else '%s+0x%x' % (n, va - v)
            if not sz and v == va:
                return n
        return None

def s16(x):
    return ((x + 0x8000) & 0xffff) - 0x8000

def dis(path, start, end, show_bytes=True):
    elf = Elf(path)
    off = elf.vaddr_to_off(start)
    assert off is not None, 'range not in a file-backed segment'
    code = elf.b[off:off + (end - start)]
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    regs = {}
    fregs = {}
    out = []
    for ins in md.disasm(code, start):
        m, op = ins.mnemonic, ins.op_str
        note = ''
        parts = op.split(', ')
        try:
            if m in ('lui',) and len(parts) == 2:
                regs[parts[0]] = int(parts[1], 0) << 16
            elif m in ('addiu',) and len(parts) == 3 and parts[1] in regs and parts[2].startswith('0x'):
                regs[parts[0]] = (regs[parts[1]] + s16(int(parts[2], 0))) & 0xffffffff
                if regs[parts[1]] is not None:
                    st = elf.string_at(regs[parts[0]])
                    if st is not None:
                        note = '; 0x%x "%s"' % (regs[parts[0]], st.replace('\n', '\\n')[:100])
            elif m == 'lw' and len(parts) == 2 and '($gp)' in parts[1]:
                addr = (elf.gp + s16(int(parts[1].split('(')[0], 0))) & 0xffffffff if parts[1].split('(')[0] else elf.gp
                name = elf.rel.get(addr)
                if name and name[0]:
                    note = '; GOT[0x%x] = %s' % (addr, name[0])
                    regs[parts[0]] = None
                else:
                    # local GOT slot: holds the link-time vaddr of its target (PLT stub or rodata/data base)
                    val = elf.read32(addr)
                    fn = elf.func_name(val) if val is not None and (val & 0xffff) else None
                    if val is None:
                        note = '; GOT[0x%x] = ?' % addr
                    elif fn:
                        note = '; GOT[0x%x] -> %s' % (addr, fn)
                        regs[parts[0]] = None
                        fregs[parts[0]] = fn
                    else:
                        note = '; GOT[0x%x] -> 0x%x (base)' % (addr, val)
                        regs[parts[0]] = val
            elif m in ('lw', 'move', 'addu') and len(parts) >= 2:
                src = parts[1]
                if m == 'move' and src in regs:
                    regs[parts[0]] = regs[src]
                if m == 'lw' and src in regs:
                    addr = regs[src]
                    if m == 'lw':
                        offx = parts[2].split('(')[0]
                        addr = (addr + s16(int(offx, 0))) & 0xffffffff if offx else addr
                        s = elf.string_at(addr)
                        if s is not None:
                            note = '; -> 0x%x "%s"' % (addr, s.replace('\n', '\\n')[:90])
                        else:
                            note = '; -> [0x%x]' % addr
                    else:
                        s = elf.string_at(addr)
                        if s is not None:
                            note = '; 0x%x "%s"' % (addr, s.replace('\n', '\\n')[:90])
            elif m == 'jalr' and op in fregs:
                note = '; call %s' % fregs.pop(op)
            elif m in ('jal', 'j', 'b') and op.startswith('0x'):
                t = int(op, 0)
                if m == 'jal':
                    fn = elf.func_name(t)
                    if fn:
                        note = '; %s' % fn
                    elif elf.rel.get(t):
                        note = '; PLT %s' % elf.rel[t][0]
        except Exception as ex:  # annotation is best effort
            note = ' ; !' + str(ex)
        fn = elf.func_name(ins.address)
        if fn and '+' not in fn:
            out.append('\n; ---- %s (0x%x) ----' % (fn, ins.address))
        out.append('  %06x:  %-8s %-34s %s%s' % (ins.address, ins.bytes.hex() if show_bytes else '', m, op, (' ' + note) if note else ''))
    return '\n'.join(out)

if __name__ == '__main__':
    a = sys.argv
    print(dis(a[1], int(a[2], 16), int(a[3], 16)))
