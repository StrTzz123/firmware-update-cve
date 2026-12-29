#!/usr/bin/env python3
"""Copy the captured outputs of this report's PoC runs into poc/emu/evidence/ and write SHA256SUMS.

usage: collect_evidence.py --work <_work> --forged-work <_work/forger>
      (stack scenario run with --work, forged scenario with --forged-work)
"""
import argparse, hashlib, shutil, sys
from pathlib import Path

EV = Path(__file__).resolve().parent / 'evidence'
FILES = [
    ('static re-verification (poc/static_checks.py)', 'static_checks.txt', '{work}/static_checks.txt'),
    ('fresh unpack of the release ZIP (poc/unpack_fw.py)', 'unpack_stock.log', '{work}/verify_unpack.log'),
    ('forged image built from the stock R1.0 image (poc/forge_image.py)', 'forge.log', '{forged}/forge.log'),
    ('forged image unpacked again with the stock unpacker (poc/unpack_fw.py --img)', 'unpack_forged.log', '{forged}/unpack.log'),
    ('level 2: vendor gate under Unicorn (poc/emu/emu_gate.py)', 'l2_transcript.txt', '{work}/emu/l2_transcript.txt'),
    ('level 1, forged scenario: transcript of poc/emu/vm_poc.py', 'vm_transcript_forged.txt', '{forged}/emu/transcript-R1-forged.txt'),
    ('level 1, forged scenario: raw serial console', 'vm_console_forged.log', '{forged}/emu/console-R1-forged.log'),
    ('level 1, forged scenario: QEMU command line', 'vm_qemu_forged.cmd', '{forged}/emu/qemu-R1-forged.cmd'),
    ('level 1, stack scenario: transcript of poc/emu/vm_poc.py', 'vm_transcript_stack.txt', '{work}/emu/transcript-R1-stack.txt'),
    ('level 1, stack scenario: raw serial console', 'vm_console_stack.log', '{work}/emu/console-R1-stack.log'),
    ('level 1, stack scenario: QEMU command line', 'vm_qemu_stack.cmd', '{work}/emu/qemu-R1-stack.cmd'),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--forged-work', required=True)
    a = ap.parse_args()
    d = {'work': a.work, 'forged': a.forged_work}
    EV.mkdir(exist_ok=True)
    for old in EV.iterdir():                           # outputs of an earlier attempt of this same report
        if old.is_file():
            old.unlink()
    for desc, name, src in FILES:
        shutil.copyfile(src.format(**d), EV / name)
        print('%-26s %s' % (name, desc))
    lines = ['%s  %s' % (hashlib.sha256((EV / n).read_bytes()).hexdigest(), n) for _, n, _ in FILES]
    (EV / 'SHA256SUMS').write_text('\n'.join(lines) + '\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
