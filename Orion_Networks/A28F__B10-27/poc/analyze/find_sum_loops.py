#!/usr/bin/env python3
"""Enumerate the image-header magic constants, the call sites of the known check routines and two
byte-handling idioms in the NOS image.

usage: python3 -I find_sum_loops.py <images_dir>

Used for the report: the `lui 0xffdc .. ori 0xcbf2` magic sites and the `jal` call-site lists.
Patterns (MIPS32 BE instruction encodings):
  lbu $v0,($v0); sll $v0,24; sra $v0,24   90420000 00021600 00021603   sign-extended byte (generic
                                                                            char idiom, NOT specific to checksums)
  lb  $v0,($v0)                            80420000                     generic signed byte load
  magic 0xFFDCCBF2                         lui r,0xffdc (3c0Xffdc) followed within 8 instr by ori r,r,0xcbf2 (34XXcbf2)
"""
import struct
import sys
from pathlib import Path

CHECKS = {0x8049EA10: 'extOamFileCrcCheck', 0x8073C890: 'online_upgrade_header_check', 0x8088AD68: 'web_upload_header_check'}


def load(path):
    raw = path.read_bytes()
    phoff, phentsize, phnum = struct.unpack_from('>I', raw, 28)[0], struct.unpack_from('>H', raw, 42)[0], \
        struct.unpack_from('>H', raw, 44)[0]
    segs = []
    for i in range(phnum):
        p_type, p_off, p_va, _, p_filesz = struct.unpack_from('>IIIII', raw, phoff + i * phentsize)
        if p_type == 1 and p_type != 0:
            segs.append((p_va, raw[p_off:p_off + p_filesz]))
    return segs


def main():
    images = Path(sys.argv[1])
    segs = load(images / 'NOS.bin')
    va, data = segs[0]                     # .text
    words = [struct.unpack_from('>I', data, i)[0] for i in range(0, len(data) - 3, 4)]
    print('NOS .text 0x%08X..0x%08X (%d words)' % (va, va + len(words) * 4, len(words)))

    def hit(pred, name):
        res = [i for i in range(len(words) - 4) if pred(words[i:i + 5])]
        print(f'{name:<52} {len(res)} site(s): ' + ', '.join(f'0x{va + 4 * i:08X}' for i in res[:16]))

    hit(lambda w: w[0] == 0x90420000 and w[1] == 0x00021600 and w[2] == 0x00021603,
        'lbu $v0,($v0); sll 24; sra 24  (SIGNED byte sum loop)')
    hit(lambda w: w[0] == 0x80420000, 'lb $v0,($v0)               (signed byte load)')
    hit(lambda w: (w[0] >> 26) == 0x0F and (w[0] & 0xFFFF) == 0xFFDC and any(
        (x >> 26) == 0x0D and (x & 0xFFFF) == 0xCBF2 for x in w[1:5]),
        'lui 0xffdc .. ori 0xcbf2         (image magic 0xFFDCCBF2)')
    for tgt, name in CHECKS.items():
        res = [i for i, w in enumerate(words) if (w >> 26) == 3 and
               (((va + 4 * i + 4) & 0xF0000000) | ((w & 0x3FFFFFF) << 2)) == tgt]
        print(f'jal 0x{tgt:08X} {name:<33} {len(res)} call site(s): ' + ', '.join(f'0x{va + 4 * i:08X}' for i in res[:16]))
    boot = (images / 'Bootstrap.bin').read_bytes()
    bw = [struct.unpack_from('>I', boot, i)[0] for i in range(0, len(boot) - 3, 4)]
    for needle, name in ((0x80420000, 'lb $v0,($v0)'), (0x90420000, 'lbu $v0,($v0)')):
        res = [i for i, w in enumerate(bw) if w == needle]
        print(f'Bootstrap.bin {name:<22} {len(res)} site(s): ' + ', '.join(f'0x{0x83500000 + 4 * i:08X}' for i in res[:12]))
    res = [i for i, w in enumerate(bw) if (w >> 26) == 0x0F and (w & 0xFFFF) == 0xFFDC and any(
        (x >> 26) == 0x0D and (x & 0xFFFF) == 0xCBF2 for x in bw[i + 1:i + 5])]
    print('Bootstrap.bin image magic 0xFFDCCBF2      %d site(s): ' % len(res) +
          ', '.join(f'0x{0x83500000 + 4 * i:08X}' for i in res[:12]))


if __name__ == '__main__':
    main()
