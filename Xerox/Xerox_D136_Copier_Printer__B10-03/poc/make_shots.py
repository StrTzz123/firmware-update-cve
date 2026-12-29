#!/usr/bin/env python3
"""B10-03 - render the report screenshots (image/1.png .. image/5.png) from the real firmware bytes
and from the transcript of poc/emu_minios_dlid.py.  Needs capstone (iotverify env) and shot.py.

Usage:
  ~/.conda/envs/iotverify/bin/python -I make_shots.py <D136CP_XC_350221_171006.bin> <transcript.txt> <report_dir>
  (run poc/emu_minios_dlid.py first and save its output as <transcript.txt>)
"""
import hashlib
import re
import struct
import subprocess
import sys
import zlib
from pathlib import Path

import capstone as cs

SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
md = cs.Cs(cs.CS_ARCH_PPC, cs.CS_MODE_32 | cs.CS_MODE_BIG_ENDIAN)


def listing(blob, base, ranges):
    """Disassemble real bytes; one line per instruction, '; ---' separator between ranges."""
    lines = []

    def st(a):
        o = a - base
        if 0 <= o < len(blob) - 8:
            t = blob[o:o + 90].split(b'\0')[0]
            if len(t) >= 6 and all(32 <= c < 127 or c in (10, 9) for c in t):
                return '   ; "%s"' % t.decode().replace('\n', '\\n')
        return ''

    for s, e in ranges:
        regs = {}
        lines.append('; ---- %s @ 0x%08X-0x%08X (image offset 0x%X) ----' % (
            'code' if not lines else 'code (continued)', base + s, base + e - 4, s))
        for ins in md.disasm(blob[s:e], base + s):
            op = [x.strip() for x in ins.op_str.split(',')]
            extra = ''
            if ins.mnemonic == 'lis' and op[0] != 'r0':
                regs[op[0]] = int(op[1], 0) << 16
            elif ins.mnemonic == 'addi' and len(op) == 3 and op[1] == op[0] and op[0] in regs:
                a = (regs.pop(op[0]) + int(op[2], 0)) & 0xffffffff
                extra = '   ; = 0x%08x%s' % (a, st(a))
            elif ins.mnemonic in ('ori',) and len(op) == 3 and op[1] == op[0] and op[0] in regs:
                a = regs.pop(op[0]) | int(op[2], 0)
                extra = '   ; = 0x%08x' % a
            l = '%08x  %-8s %s%s' % (ins.address, ins.mnemonic, ins.op_str, extra)
            lines.append(l if len(l) <= 110 else l[:105] + '..."')
    return lines


def hexdump(blob, base, start, length):
    out = []
    for i in range(start, start + length, 16):
        row = blob[i:i + 16]
        out.append('%08x  %s  %s' % (base + i, ' '.join(row[j:j + 2].hex() for j in range(0, len(row), 2)),
                                    ''.join(chr(c) if 32 <= c < 127 else '.' for c in row)))
    return out


def find(lines, *needles):
    """Line numbers (1-based) of the lines that contain every substring of any one needle tuple."""
    hit = []
    for i, l in enumerate(lines, 1):
        if any(all(n in l for n in grp) for grp in needles):
            hit.append(i)
    assert hit, needles
    return hit


def render(report_dir, name, title, lines, hl):
    bad = [l for l in lines if len(l) > 110]
    assert not bad, bad
    out = report_dir / 'image' / name
    spec = report_dir / '_work' / ('spec_%s.json' % name.replace('.png', ''))
    spec.write_text(__import__('json').dumps({
        'output': str(out.resolve()), 'lang': 'text', 'start_line': 1, 'hl_lines': hl,
        'title': title, 'code': '\n'.join(lines) + '\n'}))
    r = subprocess.run([sys.executable, '-I', SHOT, str(spec)], capture_output=True, text=True,
                       env={'PATH': '/usr/local/bin:/usr/bin:/bin', 'HOME': str(Path.home())})
    print(r.stdout.strip() or r.stderr.strip()[-400:])
    assert out.exists(), out
    Path(str(out)[:-4] + '.html').unlink(missing_ok=True)


def main():
    bin_ = open(sys.argv[1], 'rb').read()
    transcript = Path(sys.argv[2]).read_text().splitlines()
    report_dir = Path(sys.argv[3]).resolve()
    report_dir.joinpath('image').mkdir(exist_ok=True)
    report_dir.joinpath('_work').mkdir(exist_ok=True)

    rom = bin_[0x59D4F0:0x59D4F0 + 0x80000]                       # MiniOS, flash 0xFFF00000 (table @0x3F0)
    block = bin_[0x3FC:0x3FC + 0x11D0F4]                           # dlID block, flash 0xF8000000 (table @0x380)
    ident, size, csum = struct.unpack_from('>III', bin_, 0x400)
    small = zlib.decompress(block[0x21:0x21 + size - 3])           # downLoad.bin, loaded at 0x00010000

    # 1. MiniOS boot ROM: the dlID gate -------------------------------------------------------
    L = listing(rom, 0xFFF00000, [(0x558C, 0x55CC), (0x58B0, 0x5944), (0x5684, 0x56A4)])
    L.insert(0, '; MiniOS boot ROM image: package file 0x59D4F0, 0x80000 bytes, written to flash 0xFFF00000')
    L.insert(1, '; PPC32 big-endian, executed in place. sha256(d354fbecdb52bccb...). Unmodified vendor code.')
    hl = find(L, ('cmpw', 'r11, r0'), ('beq', '0xfff058b0'), ('bl', '0xfff4d488'), ('cmpwi', 'r3, -1'),
              ('bne', '0xfff055bc'), ('beq', '0xfff05684'), ('blrl',), ('lwz', '0xc(r29)'))
    render(report_dir, '1.png', 'MiniOS boot ROM (flash 0xFFF00000) 0xFFF0558C-0xFFF05940: dlID gate = 4-byte tag + inflate, then blrl',
           L, hl)

    # 2. downLdrSumCheckForOuter in downLoad.bin ------------------------------------------------
    L = listing(small, 0x10000, [(0xCC7E0, 0xCC8F4)])
    L.insert(0, '; downLoad.bin (dlID payload, inflated to 0x00010000, sha256 f470f097ae639389...): downLdrSumCheckForOuter')
    L.insert(1, '; r3 = header, r4 = data offset, r5 = length; expected = BE32 at hdr[0x54]; hdr[0x10]==0 && hdr[0x49]==1: LE16')
    hl = find(L, ('lbzx', 'r0, r3, r10'), ('add', 'r8, r8, r0'), ('add', 'r8, r8, r11'),
              ('cmpw', 'r7, r8'), ('bne', '0xdc8d0'), ('is ERROR'), ('li', 'r3, -1'), ('check sum is OK'))
    render(report_dir, '2.png', 'downLoad.bin (file 0x41D, inflated) 0xDC7E0-0xDC8F0: downLdrSumCheckForOuter - additive sum only',
           L, hl)

    # 3. package layout -----------------------------------------------------------------------
    L = ['; D136CP_XC_350221_171006.bin  sha256 e169106434a2523ff817c94dd96c131b1af7238a172a1c27cb0bb907ad0128cd',
         '; %d bytes; sha256 verified equal for the zip member' % len(bin_)]
    p = 0x314
    for i in range(1, struct.unpack_from('>I', bin_, 0x88)[0] + 1):
        tag = bin_[p + 32:p + 64].replace(b'\0', b'').decode('ascii').strip()
        length, nxt = struct.unpack_from('>II', bin_, p + 64)
        off = p + (0xE8 if i == 1 else 0x58)
        L.append('component %2d  header=%#010x data=%#010x len=%#010x  %-14s' % (i, p, off, length, tag))
        p = nxt
    L.append('; address table inside the component-1 header (flash address, size, offset relative to file 0x314):')
    for t, note in ((0x368, 'controller region 0xFBA80000'), (0x374, 'controller main image -> 0xF8000000'),
                    (0x380, 'dlID block (downLoad.bin) -> 0xF8000000'), (0x3B4, 'empty ROM -> 0xFFE80000'),
                    (0x3C0, 'resources -> 0xFFA80000'), (0x3E4, 'MiniOS copy -> 0xFFE80000'),
                    (0x3F0, 'MiniOS boot ROM -> 0xFFF00000')):
        a, sz, rel = struct.unpack_from('>III', bin_, t)
        L.append('  @%#05x  %08x %08x %08x  file %#x  %s' % (t, a, sz, rel, rel + 0x314, note))
    L.append('; file 0x3FC: dlID record (16 bytes) + pad + 0x08 + zlib stream at 0x41D')
    L += hexdump(bin_, 0, 0x3FC, 0x30)
    L.append('; vendor routine 0xFFF1A794(base=0xF8000020, size=0x%X, unit=4) = 0x%08X = the stored field' % (size, csum))
    hl = find(L, ('0x380', 'dlID block'), ('0x3f0', 'MiniOS boot ROM'), ('000003fc', '646c'), ('00000400',),
              ('00000410', '0878'), ('vendor routine 0xFFF1A794',))
    render(report_dir, '3.png', 'Firmware package: DOWNLOAD DATA address table and dlID record (file 0x334-0x41F)', L, hl)

    # 4/5. emulation transcript ----------------------------------------------------------------
    t = [l for l in transcript if l.strip()]
    cut = next(i for i, l in enumerate(t) if l.startswith('== stage 2'))
    s1, s2 = t[:cut], t[cut:]
    render(report_dir, '4_emulation.png',
           'Unicorn (PPC32 BE) poc/emu_minios_dlid.py, stage 1: MiniOS ROM code deciding on the dlID record', s1,
           find(s1, ('EQUAL',), ('[shipped]',), ('control transferred to r31 = 0x00010000'),
                ('[forged, stale CheckSum]',), ('marker found',), ('incorrect data check',), ('r31 = 0xfff80000')))
    render(report_dir, '5_emulation.png',
           'Unicorn (PPC32 BE) poc/emu_minios_dlid.py, stage 2: downLdrSumCheckForOuter inside downLoad.bin', s2,
           find(s2, ('check sum is OK',), ('is ERROR',), ('-> -1',), ('recomputed by attacker',)))


if __name__ == '__main__':
    main()
