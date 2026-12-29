#!/usr/bin/env python3
"""Find ARM literal-pool references to a string and the LDR instructions that load them.

Usage: python xref_string.py <elf> <string_va>

Prints every ``ldr rX, [pc, #imm]`` whose literal word equals <string_va>, i.e. the code
sites that materialise the string address.  Needs capstone (conda env ``iotverify``).
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_LITTLE_ENDIAN, CS_MODE_ARM


def main():
    data = open(sys.argv[1], 'rb').read()
    target = int(sys.argv[2], 0)
    needle = struct.pack('<I', target)
    phoff, = struct.unpack_from('<I', data, 0x1c)
    _phentsize, phnum = struct.unpack_from('<HH', data, 0x2a)
    segs = []
    for i in range(phnum):
        t, off, va, _pa, fsz, _msz, fl, _al = struct.unpack_from('<8I', data, phoff + i * 32)
        if t == 1:
            segs.append((va, off, fsz, fl))
    pools = set()
    for va, off, fsz, _fl in segs:
        pos = off
        while True:
            pos = data.find(needle, pos, off + fsz)
            if pos < 0 or pos % 4:
                break
            pools.add(va + pos - off)
            pos += 4
    print('literal pool words holding %#x: %s' % (target, ', '.join(hex(p) for p in sorted(pools))))
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True  # keep going across literal pools embedded in .text
    for va, off, fsz, fl in segs:
        if not fl & 1:
            continue
        for ins in md.disasm(data[off:off + fsz], va):
            if ins.mnemonic != 'ldr' or '[pc, #' not in ins.op_str:
                continue
            imm = int(ins.op_str.split('[pc, #')[1].rstrip(']'), 0)
            lit = ((ins.address + 8) & ~3) + imm
            if lit in pools:
                print('%08x  %s %s   -> [%#x]' % (ins.address, ins.mnemonic, ins.op_str, lit))


if __name__ == '__main__':
    main()
