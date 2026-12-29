#!/usr/bin/env python3
"""Render the two emulation screenshots from the recorded evidence files (verbatim lines only).

usage: mkshots_emu.py <poc/emu/evidence dir> <image_dir> <tools/shot/shot.py>
  <image_dir>/4_emulation.png  full-system run A transcript  (l1_run_A_forged_restamp_reset1.txt)
  <image_dir>/5_emulation.png  Level-2 dumpimage -c results  (l2_dumpimage_check.log)
"""
import json, re, subprocess, sys
from pathlib import Path

EV = Path(sys.argv[1]); IMG = Path(sys.argv[2]); SHOT = sys.argv[3]
IMG.mkdir(parents=True, exist_ok=True)


def render(spec, stem):
    spf = IMG / (stem + '.spec.json')
    spf.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, SHOT, str(spf)], capture_output=True, text=True)
    print(stem, 'rc=', r.returncode, (r.stdout + r.stderr).strip()[-160:])
    spf.unlink(missing_ok=True)
    (IMG / (stem + '.html')).unlink(missing_ok=True)


# ---------------------------------------------------------------- 4: full system
lines = (EV / 'l1_run_A_forged_restamp_reset1.txt').read_text().splitlines()
hl = [i + 1 for i, l in enumerate(lines) if any(k in l for k in (
    '{"result":"0"', 'LAB-SYSUPGRADE: vendor', 'md5=b77c2b12', 'Flashed u-boot-', 'md5=17e1d36b', 'Flashed ubi-', 'Upgrade completed',
    'md5 17e1d36b', 'md5 b77c2b12'))]
render(dict(output=str(IMG / '4_emulation.png'), lang='text', start_line=1, code='\n'.join(lines) + '\n', hl_lines=hl,
            title='B02-03 Emulation (Level 1, full system: qemu-system-aarch64 virt + unmodified vendor firmware) — forged image accepted, '
                  'attacker u-boot + rootfs handed to the flash utilities'), '4_emulation')

# ---------------------------------------------------------------- 5: Level 2
# group the log into sections ("## n. ...") and per-image blocks ("dumpimage -c <name>  [sha256 ...]" + following lines)
src = [l[:150] for l in (EV / 'l2_dumpimage_check.log').read_text().splitlines()]
out = [l for l in src if l.startswith('# ')][:2]
sections = []
for l in src:
    if l.startswith('## '):
        sections.append([l])
    elif sections:
        sections[-1].append(l)
by = {s[0].split()[1].rstrip('.'): s for s in sections}          # '1', '2', '2b', '3'
assert sorted(by) == ['1', '2', '2b', '3'], sorted(by)


IMAGES = ['WAP-8131-V1-S-Build20221116092728-EN.ubin', 'evil_restamp.ubin', 'evil_badcrc.ubin']
LABEL = dict(zip(IMAGES, ['the vendor image', 'evil_restamp.ubin', 'evil_badcrc.ubin']))


def blocks(sec):
    """list of the 3 per-image blocks (header line "dumpimage -c <image>" + result lines), in the fixed order IMAGES"""
    bl = {}
    for l in sec[1:]:
        if l.startswith('dumpimage -c'):
            cur = bl.setdefault(l.split()[2], [l])
        elif bl:
            cur.append(l)
    assert list(bl) == IMAGES, list(bl)
    return bl


def take(key, keep):
    """append the section header, the blocks of the images in `keep`, and for the dropped ones an annotation that is
    derived from their actual lines (exit codes, records written to sec_auth)"""
    bl = blocks(by[key])
    out.append(by[key][0])
    for img in IMAGES:
        if img in keep:
            out.extend(bl[img])
    dropped = [i for i in IMAGES if i not in keep]
    if dropped:
        rec = lambda img: [l for l in bl[img] if l.lstrip().startswith('0x')]
        code = {l.split()[-1] for img in dropped for l in bl[img] if '-> exit code' in l}
        assert len(code) == 1, code
        msg = 'exit code %s' % code.pop()
        if rec(dropped[0]):
            assert all(rec(i) == rec(dropped[0]) for i in dropped)
            if keep:
                assert all(rec(i) == rec(dropped[0]) for i in keep), 'records differ between images'
            r = rec(dropped[0])
            msg += ', same %d record%s written to sec_auth' % (len(r), '' if len(r) == 1 else 's')
            if not any('tmp_kernel' in l for l in r):
                msg += ' (no kernel)'
        who = 'all 3 blocks' if len(dropped) == 3 else ' and '.join(LABEL[i] for i in dropped)
        out.append('    (... %s skipped: %s ...)' % (who, msg))


take('1', IMAGES)
take('2', ['evil_restamp.ubin'])
take('2b', [])
take('3', IMAGES)
text = '\n'.join(out) + '\n'
print(text)
hl = [i + 1 for i, l in enumerate(out) if '-> exit code' in l]
render(dict(output=str(IMG / '5_emulation.png'), lang='text', start_line=1, code=text, hl_lines=hl,
            title='B02-03 Emulation (Level 2, qemu-aarch64 user mode): unmodified vendor /usr/bin/dumpimage -c on the vendor image '
                  'and 2 forged images, 4 device-state scenarios'), '5_emulation')
