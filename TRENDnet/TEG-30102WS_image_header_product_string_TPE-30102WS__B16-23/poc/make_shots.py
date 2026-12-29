#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py (run on the Tsinghua server).

usage: python3 make_shots.py <report_dir>
Sources: the disassembly listings in poc/disasm/, the command outputs saved in
emulation_evidence/ and the annotated excerpts written to poc/disasm/*_annotated.txt.
Lines ending in ";# ..." carry an annotation added for the report; everything
before it is the unmodified llvm-objdump output.
"""
import json, os, subprocess, sys
from pathlib import Path

RD = Path(sys.argv[1]).resolve()
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
D, EV, IMG = RD / 'poc/disasm', RD / 'emulation_evidence', RD / 'image'
IMG.mkdir(exist_ok=True)


def annotated(src, first, last, notes, dst):
    lines = (D / src).read_text().split('\n')[first - 1:last]
    for n, text in notes.items():
        lines[n - first] = lines[n - first].rstrip() + '   ;# ' + text
    (D / dst).write_text('\n'.join(lines) + '\n')
    return D / dst


def shot(name, title, code_file, start_line, hl, lang='text'):
    spec = dict(output=str(IMG / name), code_file=str(code_file), lang=lang, start_line=start_line,
                hl_lines=hl, title=title)
    sp = RD / '_work' / 'shots' / (name + '.json')
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([os.path.expanduser('~/.conda/envs/iotverify/bin/python'), str(SHOT), str(sp)],
                       capture_output=True, text=True)
    print(name, 'rc=%d' % r.returncode, (r.stderr or r.stdout).strip()[-200:])


a = annotated('mscc_vimage_validate.asm', 22, 80, {
    22: 's18 = signature TYPE, read from the image itself (image+0x58)',
    28: 'type not 1/2/3 -> "Type %d signature is unsupported"',
    31: 'type 1 = plain MD5: signature must be 16 bytes, no key involved',
    70: 'MD5 over [image,sig) + 16 zero bytes + [sig+16,signed_end)  (0x630c50 = internal MD5)',
    75: 'memcmp(computed_md5, stored_signature, 16)',
    80: 'equal -> logs "MD5 signature validated", returns 1 (valid)',
}, 'mscc_vimage_validate_annotated.txt')
shot('1.png', 'switch_app (TEG-30102WS 1.00.21): mscc_vimage_validate @0x631284 - algorithm is image-selected, type 1 = unkeyed MD5',
     a, 22, [22, 28, 31, 70, [75, 78], 80], 'text')

b = annotated('mscc_vimage_stage2_check_tlv.asm', 135, 166, {
    136: 'sig type = stage-2 TLV header field +0x10 (parsed into sp+0x30..0x44)',
    145: 'type 1 -> MD5 path (types 2/3 -> RSA-SHA256/512)',
    148: 'digest must be 16 bytes',
    156: 'MD5 over the whole TLV minus its last 16 bytes',
    160: 'memcmp(computed_md5, TLV end-16, 16)',
    165: 'equal -> logs "MD5 signature validated", returns 1 (valid)',
}, 'mscc_vimage_stage2_check_tlv_annotated.txt')
shot('2.png', 'switch_app: mscc_vimage_stage2_check_tlv @0x632860 - every rootfs/app/www TLV also accepts unkeyed MD5',
     b, 135, [136, 145, 148, 156, [160, 163], 165], 'text')

shot('3.png', 'switch_app call graph (capstone scan, poc/xref.py): every update path calls FirmwareDownload::check() -> firmware_check()',
     D / 'xref.txt', 1, [[3, 8], [13, 15]], 'text')

f = (EV / 'fwcheck_forge_verify.txt').read_text().split('\n')
(D / 'forge_verify_excerpt.txt').write_text('\n'.join(f[18:54]) + '\n')
shot('4.png', 'host (Tsinghua server): forge a tampered .mfi, re-stamp the MD5 only - all digests pass; control without re-stamp fails',
     D / 'forge_verify_excerpt.txt', 19, [20, 28, 32, 44, [52, 54]], 'text')

shot('5_emulation.png', 'full-system QEMU (Malta, vendor rootfs + unmodified switch_app): firmware_check() ACCEPTS the MD5-re-stamped tampered image',
     EV / 'fwcheck_fullsystem.excerpt.txt', 1, [4, 11, 22, 23, 27, 38, 43, 54], 'text')
