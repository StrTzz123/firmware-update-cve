#!/usr/bin/env python3
"""B08-07 static verification helper for hicore (ARM, stripped).

Usage:
  dis.py <hicore> ph                              # program headers / vaddr<->file offset
  dis.py <hicore> str <substr> [...]              # rodata string search (prints vaddr)
  dis.py <hicore> dis <vaddr_hex> <len> [thumb]   # disassemble at a virtual address
  dis.py <hicore> hex <vaddr_hex> <len>           # hexdump at a virtual address
  dis.py <hicore> xref <vaddr_hex>                # literal-pool / BL xrefs to a vaddr
  dis.py <hicore> strxref <substr>                # literal-pool xrefs (LDR pc-rel) to a string
"""
import struct, sys
from pathlib import Path
import capstone
from elftools.elf.elffile import ELFFile


class Bin:
    def __init__(self, path):
        self.data = Path(path).read_bytes()
        self.segs = []
        with open(path, 'rb') as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s['p_type'] == 'PT_LOAD':
                    self.segs.append((s['p_vaddr'], s['p_memsz'], s['p_offset'], s['p_filesz']))
            self.entry = elf.header['e_entry']

    def off(self, va):
        for v, msz, off, fsz in self.segs:
            if v <= va < v + fsz:
                return off + va - v
        raise ValueError('vaddr 0x%x not file-backed' % va)

    def read(self, va, n):
        o = self.off(va)
        return self.data[o:o + n]

    def va_of(self, off):
        for v, msz, o, fsz in self.segs:
            if o <= off < o + fsz:
                return v + off - o
        raise ValueError('offset 0x%x not mapped' % off)


def str_find(b, sub):
    out = []
    i = b.data.find(sub)
    while i != -1:
        out.append(i)
        i = b.data.find(sub, i + 1)
    return out


def str_start(b, off):
    s = off
    while s > 0 and b.data[s - 1] not in (0,) and 32 <= b.data[s - 1] < 127:
        s -= 1
    return s


def dis(b, va, n, thumb=False):
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB if thumb else capstone.CS_MODE_ARM)
    md.skipdata = True
    code = b.read(va, n)
    for ins in md.disasm(code, va):
        print('0x%06x:  %08x  %-8s %s' % (ins.address, int.from_bytes(code[ins.address - va:ins.address - va + ins.size], 'little'), ins.mnemonic, ins.op_str))


def xrefs(b, target):
    """ARM literal pools: LDR rX, [pc, #imm] loads a 32-bit word equal to target; also BL/B targets."""
    res = []
    code = b.data
    for v, msz, off, fsz in b.segs:
        for o in range(off, off + fsz - 3, 4):
            w = struct.unpack_from('<I', code, o)[0]
            if w == target:
                res.append(('word', b.va_of(o)))
    return res


def main():
    b = Bin(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == 'ph':
        print('entry 0x%x' % b.entry)
        for v, msz, off, fsz in b.segs:
            print('PT_LOAD vaddr=0x%06x memsz=0x%06x off=0x%06x filesz=0x%06x' % (v, msz, off, fsz))
    elif cmd == 'str':
        for sub in sys.argv[3:]:
            needle = sub.encode('latin1').decode('unicode_escape').encode('latin1')
            for off in str_find(b, needle):
                s = str_start(b, off)
                # only string starts (preceded by NUL) are real strings; print both
                end = b.data.find(b'\0', s)
                try:
                    va = b.va_of(s)
                except ValueError:            # section-header string table etc.: not loaded at runtime
                    continue
                print('%-22r off=0x%06x strstart=0x%06x vaddr=0x%06x  %r' % (sub, off, s, va, b.data[s:end][:90]))
    elif cmd == 'dis':
        dis(b, int(sys.argv[3], 16), int(sys.argv[4], 0), len(sys.argv) > 5 and sys.argv[5] == 'thumb')
    elif cmd == 'hex':
        va, n = int(sys.argv[3], 16), int(sys.argv[4], 0)
        d = b.read(va, n)
        for i in range(0, n, 16):
            print('%06x: %s  %s' % (va + i, ' '.join('%02x' % c for c in d[i:i + 16]), ''.join(chr(c) if 32 <= c < 127 else '.' for c in d[i:i + 16])))
    elif cmd == 'xref':
        for kind, va in xrefs(b, int(sys.argv[3], 16)):
            print('%s 0x%06x' % (kind, va))
    elif cmd == 'strxref':
        sub = sys.argv[3].encode('latin1').decode('unicode_escape').encode('latin1')
        for off in str_find(b, sub):
            s = str_start(b, off)
            va = b.va_of(s)
            print('string %r at vaddr 0x%06x' % (b.data[s:b.data.find(b"\0", s)][:60], va))
            for kind, x in xrefs(b, va):
                print('   word xref at vaddr 0x%06x' % x)


if __name__ == '__main__':
    main()
