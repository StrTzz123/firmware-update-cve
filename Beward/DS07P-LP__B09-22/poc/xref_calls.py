#!/usr/bin/env python3
"""List every ARM ``bl``/``b`` site that targets a given address inside the executable segment.

Usage: python xref_calls.py <elf> <target_va> [<target_va> ...]      (needs capstone, conda env iotverify)
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN


def main():
    data = open(sys.argv[1], 'rb').read()
    targets = [int(a, 0) for a in sys.argv[2:]]
    phoff, = struct.unpack_from('<I', data, 0x1c)
    _pe, pn = struct.unpack_from('<HH', data, 0x2a)
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md.skipdata = True
    for i in range(pn):
        t, off, va, _pa, fsz, _msz, fl, _al = struct.unpack_from('<8I', data, phoff + i * 32)
        if t != 1 or not fl & 1:
            continue
        hits = {}
        for ins in md.disasm(data[off:off + fsz], va):
            if ins.mnemonic in ('bl', 'blx') and ins.op_str.startswith('#'):
                try:
                    dst = int(ins.op_str[1:], 0)
                except ValueError:
                    continue
                if dst in targets:
                    hits.setdefault(dst, []).append((ins.address, ins.mnemonic))
        for dst in targets:
            print('%#x called from: %s' % (dst, ', '.join('%s@%#x' % (m, a) for a, m in hits.get(dst, [])) or '(no direct call)'))


if __name__ == '__main__':
    main()
