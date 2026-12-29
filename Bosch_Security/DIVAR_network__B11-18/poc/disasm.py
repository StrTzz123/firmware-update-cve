#!/usr/bin/env python3
"""Static verification helper for B11-18 (Bosch DIVAR network V3.0.0.R.20190709).

Disassembles a byte range of a stripped, static ARM ELF with capstone and annotates
  - PC-relative literal loads (ldr rX, [pc, #imm]) with the loaded word and, when the
    word points into the image, the C string it points to,
  - branch targets,
so that constant-comparison logic (e.g. strcmp(x, "dahua")) can be read directly.

Usage:
  python3 -I disasm.py <elf> <start_hex> <end_hex> [--va] [--strings]
    addresses are FILE OFFSETS by default; with --va they are virtual addresses.
    --strings : only list C strings containing a keyword (arg after --grep)
  python3 -I disasm.py <elf> --grep dahua      (list matching C strings with offsets)
  python3 -I disasm.py <elf> --xref 0x349500   (find literal words equal to this value)
Only reads the firmware image; never executes it.
"""
import sys, struct, re
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB


class Img:
    def __init__(self, path):
        self.path = path
        with open(path, 'rb') as f:
            self.data = f.read()
        self.segs = []
        with open(path, 'rb') as f:
            elf = ELFFile(f)
            for seg in elf.iter_segments():
                if seg['p_type'] == 'PT_LOAD':
                    self.segs.append((seg['p_vaddr'], seg['p_offset'], seg['p_filesz'], seg['p_memsz']))
            self.entry = elf.header['e_entry']
        self.foff = [(va, off, sz) for va, off, sz, _ in self.segs if sz]

    def va2off(self, va):
        for v, o, sz in self.foff:
            if v <= va < v + sz:
                return va - v + o
        return None

    def off2va(self, off):
        for v, o, sz in self.foff:
            if o <= off < o + sz:
                return off - o + v
        return None

    def u32(self, off):
        return struct.unpack_from('<I', self.data, off)[0]

    def cstr(self, off, maxlen=80):
        end = self.data.find(b'\0', off, off + maxlen)
        if end < 0:
            return None
        s = self.data[off:end]
        if len(s) == 0 or any(b < 0x20 or b > 0x7e for b in s):
            return None
        return s.decode()


def disasm(img, start, end, is_va):
    cs = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    cs.detail = True
    if is_va:
        off = img.va2off(start)
    else:
        off = start
    base_va = img.off2va(off)
    code = img.data[off:off + (end - start)]
    out = []
    for ins in cs.disasm(code, base_va):
        line = '0x%08x (%08x): %-8s %s' % (ins.address, img.va2off(ins.address) or 0, ins.mnemonic, ins.op_str)
        ann = []
        m = re.match(r'(r\d+|ip|lr|sb|sl|fp), \[pc, #(-?0x[0-9a-f]+|\d+)\]', ins.op_str)
        if ins.mnemonic == 'ldr' and m:
            pc = (ins.address + 8) & ~3
            imm = int(m.group(2), 0)
            tgt = pc + imm
            toff = img.va2off(tgt)
            if toff is not None:
                w = img.u32(toff)
                s_off = img.va2off(w)
                s = img.cstr(s_off) if s_off is not None else None
                ann.append('= 0x%x (off 0x%x)%s' % (w, s_off if s_off is not None else 0, ' -> "%s"' % s if s else ''))
        if ins.mnemonic.startswith('b') or ins.mnemonic in ('bl', 'blx'):
            m2 = re.search(r'#?(-?0x[0-9a-f]+)$', ins.op_str)
            if m2:
                t = int(m2.group(1), 0)
                if t > 0x1000:
                    ann.append('-> 0x%x (off 0x%x)' % (t, img.va2off(t) or 0))
        if ann:
            line = '%-56s ; %s' % (line, ' '.join(ann))
        out.append(line)
    return out


def main():
    a = sys.argv[1:]
    img = Img(a[0])
    if '--grep' in a:
        kw = a[a.index('--grep') + 1].encode()
        for m in re.finditer(kw, img.data):
            st = img.data.rfind(b'\0', 0, m.start()) + 1
            en = img.data.find(b'\0', m.end(), m.end() + 200)
            s = img.data[st:en]
            if len(s) > 160:
                continue
            print('off 0x%06x (va 0x%08x): %r' % (st, img.off2va(st) or 0, s))
        return
    if '--xref' in a:
        val = int(a[a.index('--xref') + 1], 0)
        pat = struct.pack('<I', val)
        for m in re.finditer(re.escape(pat), img.data):
            off = m.start()
            va = img.off2va(off)
            if va is None or va % 4:
                continue
            print('literal 0x%x at off 0x%06x (va 0x%08x)' % (val, off, va))
        return
    is_va = '--va' in a
    nums = [x for x in a[1:] if x.startswith('0x')]
    start, end = int(nums[0], 16), int(nums[1], 16)
    print('\n'.join(disasm(img, start, end, is_va)))


if __name__ == '__main__':
    main()
