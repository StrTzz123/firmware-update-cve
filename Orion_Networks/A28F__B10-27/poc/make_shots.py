#!/usr/bin/env python3
"""B10-27 - render the report screenshots with tools/shot/shot.py from real firmware bytes / real logs.

usage: python3 -I make_shots.py <report_dir> <work_dir>

  1.png             bootstrap image-checksum routine 0x8350F468          (Bootstrap.bin)
  2.png             bootstrap loader 0x8350B790: header read + CRC call   (Bootstrap.bin)
  3.png             NOS extOam file-receive dispatch + signed-sum loop     (NOS.bin)
  4_emulation.png   poc/emu/logs/emu_gates.log, section 1 (bootstrap gate under Unicorn)
  5_emulation.png   poc/emu/logs/emu_gates.log, section 2 + summary (NOS gate under Unicorn)
Disassembly listings come straight from the expanded images in <work_dir>/images (capstone, MIPS32 BE);
`nop` delay-slot lines are omitted (said so in each title), nothing else is edited.
"""
import os
import struct
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'analyze'))
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN  # noqa: E402
from mipsdis import Image  # noqa: E402

SHOT = Path.home() / 'FirmwareUpdateAudit' / 'tools' / 'shot' / 'shot.py'
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_BIG_ENDIAN)
md.skipdata = False


def annotate_str(img, addr):
    b = img.read(addr, 80)
    if not b:
        return None
    end = b.find(b'\0')
    if end < 1:
        return None
    s = b[:end]
    if all(32 <= c < 127 or c in (10, 13, 9) for c in s):
        return '"%s"' % s.decode('ascii').replace('\r', '\\r').replace('\n', '\\n').replace('\t', '\\t')
    if len(b) >= 4:
        return '[word 0x%08X]' % struct.unpack('>I', b[:4])[0]
    return None


def listing(kind, images, ranges):
    """returns list of (va, text) for the instruction ranges, nops omitted"""
    img = Image(kind, images)
    out = []
    for va, n in ranges:
        last_lui = {}
        for ins in md.disasm(img.read(va, n * 4), va):
            if ins.mnemonic == 'nop':
                continue
            ops = ins.op_str.replace(' ', '').split(',')
            note = ''
            if ins.mnemonic == 'lui' and len(ops) == 2:
                last_lui[ops[0]] = (int(ops[1], 0) << 16, ins.address)
            elif ins.mnemonic in ('addiu', 'ori') and len(ops) == 3:
                reg = ops[1]                           # source register only (rt is the destination)
                if reg in last_lui and ins.address - last_lui[reg][1] <= 32:
                    imm = int(ops[2], 0)
                    if ins.mnemonic == 'addiu' and imm >= 0x8000:
                        imm -= 0x10000
                    addr = (last_lui[reg][0] + imm) & 0xFFFFFFFF
                    s = annotate_str(img, addr)
                    note = '   ; -> 0x%08X %s' % (addr, s if s else '')
                last_lui.pop(ops[0], None)             # rt is overwritten
            elif ins.mnemonic in ('jal', 'j') and ops:
                note = '   ; -> 0x%08X' % int(ops[0], 0)
            out.append((ins.address, ('0x%08X:  %-9s %-34s%s' % (ins.address, ins.mnemonic, ins.op_str, note)).rstrip()))
        out.append((None, ''))
    while out and out[-1][0] is None:
        out.pop()
    return out


def render(report, name, title, lines, hl_pred):
    hl = [i + 1 for i, (va, _) in enumerate(lines) if va is not None and hl_pred(va)]
    code = '\n'.join(t for _, t in lines) + '\n'
    assert max(len(t) for _, t in lines) <= 112, max(len(t) for _, t in lines)
    out = report / 'image' / name
    out.parent.mkdir(parents=True, exist_ok=True)
    spec = out.with_suffix('.spec.json')
    spec.write_text(__import__('json').dumps({'output': str(out.resolve()), 'lang': 'text', 'start_line': 1,
                                               'hl_lines': hl, 'title': title, 'code': code}))
    r = subprocess.run([sys.executable, str(SHOT), str(spec)], capture_output=True, text=True)
    tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or ['']
    print(f'{name:<17} lines={len(lines):<3} hl={len(hl):<3} rc={r.returncode} {tail[0][:90]}')
    if r.returncode != 0:
        print(r.stdout[-800:], r.stderr[-800:])
    for side in (out.with_suffix('.html'), spec):
        if side.exists():
            side.unlink()


def between(va, lo, hi):
    return lo <= va <= hi


def main():
    report, work = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    images = work / 'images'

    l = listing('boot', images, [(0x8350F484, 30), (0x8350F4FC, 25), (0x8350F564, 12)])
    render(report, '1.png',
           'Bootstrap 3.1.10 (Bootstrap.bin @0x83500000): image checksum routine 0x8350F468 - additive byte sum, nop omitted',
           l, lambda va: between(va, 0x8350F4B0, 0x8350F4B8) or between(va, 0x8350F52C, 0x8350F54C) or
           between(va, 0x8350F56C, 0x8350F570))

    l = listing('boot', images, [(0x8350B7F8, 15), (0x8350B9C8, 18)])
    render(report, '2.png',
           'Bootstrap loader 0x8350B790 (flash:/system_boot.Z): magic check and the only CRC call, nop omitted',
           l, lambda va: between(va, 0x8350B824, 0x8350B82C) or between(va, 0x8350B9C8, 0x8350B9D8) or
           between(va, 0x8350B9E0, 0x8350BA0C))

    l = listing('nos', images, [(0x804A1994, 19), (0x8049EA7C, 12), (0x8049EAE4, 23), (0x8049ED30, 22)])
    render(report, '3.png',
           'NOS 4.15.1584 (NOS.bin): extOam file receive 0x804A1994 calls extOamFileCrcCheck (signed sum), nop omitted',
           l, lambda va: between(va, 0x804A19D4, 0x804A19DC) or between(va, 0x8049EA90, 0x8049EA98) or
           between(va, 0x8049EAF4, 0x8049EB0C) or between(va, 0x8049ED4C, 0x8049ED54) or
           between(va, 0x8049ED6C, 0x8049ED84))

    log = (HERE / 'emu' / 'logs' / 'emu_gates.log').read_text().splitlines()
    cut = next(i for i, s in enumerate(log) if s.startswith('=== 2.'))
    part1, part2 = log[:cut], log[cut:]

    def ln(lines, pred):
        return [i + 1 for i, s in enumerate(lines) if pred(s)]

    for name, part, title, pred in (
        ('4_emulation.png', part1, 'Unicorn 2.1.4: vendor bootstrap loader 0x8350B790 run on 5 images (poc/emu/logs/emu_gates.log)',
         lambda s: 'CRC Checking' in s or 'GATE P' in s or s.startswith('[bootstrap')),
        ('5_emulation.png', part2, 'Unicorn 2.1.4: vendor NOS extOamFileCrcCheck 0x8049EA10 + summary (poc/emu/logs/emu_gates.log)',
         lambda s: 'CRC OK' in s or 'return value' in s or s.startswith('[NOS') or 'ACCEPTED' in s)):
        lines = [(i + 1, s) for i, s in enumerate(part)]
        render(report, name, title, lines, lambda va, p=pred: p(part[va - 1]))


if __name__ == '__main__':
    main()
