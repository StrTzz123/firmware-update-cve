#!/usr/bin/env python3
"""Disassemble address ranges of the vendor ix3000 main application (ARM, stripped).

Usage:  python disasm_ix3000.py <ix3000> <start_va> <end_va> [<start_va> <end_va> ...]

Virtual addresses follow the ELF program headers (ix3000: .text is mapped at
file offset + 0x8000).  Needs capstone (conda env ``iotverify``).
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN


def load(path):
    data = open(path, 'rb').read()
    assert data[:4] == b'\x7fELF' and data[4] == 1 and data[5] == 1, 'not ELF32 LE'
    phoff, = struct.unpack_from('<I', data, 0x1c)
    phentsize, phnum = struct.unpack_from('<HH', data, 0x2a)
    segs = []
    for i in range(phnum):
        p_type, p_offset, p_vaddr, _pa, p_filesz, _memsz, p_flags, _al = struct.unpack_from('<8I', data, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz, p_flags))
    return data, segs


def main():
    data, segs = load(sys.argv[1])
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True  # do not stop at undecodable words (literal pools inside .text)
    args = sys.argv[2:]
    for k in range(0, len(args), 2):
        start, end = int(args[k], 0), int(args[k + 1], 0)
        va, off, filesz, _flags = next(s for s in segs if s[0] <= start < s[0] + s[2])
        print('---- VA %#x..%#x (segment va=%#x fileoff=%#x -> file %#x)' % (start, end, va, off, off + start - va))
        chunk = data[off + start - va: off + end - va]
        for ins in md.disasm(chunk, start):
            extra = ''
            if ins.mnemonic.startswith('ldr') and '[pc, #' in ins.op_str:
                # resolve literal pool
                imm = int(ins.op_str.split('[pc, #')[1].rstrip(']'), 0)
                lit = ((ins.address + 8) & ~3) + imm
                lva, loff, lsz, _lf = next(s for s in segs if s[0] <= lit < s[0] + s[2])
                word, = struct.unpack_from('<I', data, loff + lit - lva)
                extra = '    ; [%#x] = %#x' % (lit, word)
                # annotate literal words that are pointers to a C string in the binary
                try:
                    sva, soff, ssz, _sf = next(s for s in segs if s[0] <= word < s[0] + s[2] and word - s[0] < s[2] - 4)
                except StopIteration:
                    sva = None
                if sva is not None:
                    raw = data[soff + word - sva:].split(b'\0', 1)[0][:70]
                    if len(raw) >= 3 and all(32 <= c < 127 or c in (9, 10) for c in raw):
                        extra += '  -> %r' % raw.decode('ascii').replace('\n', '\\n')
            print('%08x  %-8s %-40s%s' % (ins.address, ins.mnemonic, ins.op_str, extra))


if __name__ == '__main__':
    main()
