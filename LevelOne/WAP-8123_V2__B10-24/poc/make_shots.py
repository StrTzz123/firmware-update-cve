#!/usr/bin/env python3
"""Render the report screenshots (image/*.png) from real firmware files and captured evidence.

usage: make_shots.py <report_dir> <extracted_rootfs>

Sources: the extracted vendor rootfs (code excerpts with real line numbers),
poc/static_evidence.txt (server command output), poc/emu/evidence/ (captured emulation logs).
Lines are copied verbatim; nothing is retyped. Deletes the .html side files of shot.py.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

RD = Path(sys.argv[1]).resolve()
ROOTFS = Path(sys.argv[2]).resolve()
IMG = RD / 'image'
IMG.mkdir(exist_ok=True)
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
PY = Path.home() / '.conda/envs/iotverify/bin/python'


def src(rel, a, b):
    """Lines a..b (1-based, inclusive) of a firmware text file, CRs removed."""
    raw = (ROOTFS / rel).read_bytes().decode('latin1').replace('\r', '').split('\n')
    return '\n'.join(raw[a - 1:b]) + '\n'


def file_lines(rel):
    return (RD / rel).read_text(encoding='latin1').split('\n')


def rng(lines, start, end):
    """First contiguous block that starts at the first line containing `start` and ends at the
    first following line containing `end` (inclusive)."""
    s = next(i for i, l in enumerate(lines) if start in l)
    e = next(i for i in range(s, len(lines)) if end in lines[i])
    return s, e


def noise(l):
    return l.endswith('<- root@WAP-8123:~#') or '** rc=' in l


specs = []
static = file_lines('poc/static_evidence.txt')

# 1 ----------------------------------------------------------------------------------------------
specs.append({
    'output': str(IMG / '1.png'), 'lang': 'bash', 'start_line': 28, 'hl_lines': [35],
    'code': src('etc/init.d/configinit', 28, 36),
    'title': 'etc/init.d/configinit:35 (S98configinit) - hard-coded root password, re-applied at every boot'})

# 2 ----------------------------------------------------------------------------------------------
a, b = 4, 35          # static_evidence.txt: what line 35 does + who starts telnetd + default config
code = '\n'.join(l.replace('    # file offset, +0x400000 = vaddr', '')[:118] for l in static[a - 1:b]) + '\n'
specs.append({
    'output': str(IMG / '2.png'), 'lang': 'text', 'start_line': a,
    'hl_lines': [8, 15, 28, 32],
    'code': code,
    'title': 'poc/static_evidence.sh (server output) - chpasswd.sh writes /etc/shadow; systemconf starts telnetd'})

# 3 ----------------------------------------------------------------------------------------------
blocks = []
for a, b in ((50, 65), (79, 86)):
    blocks.append('---- poc/static_evidence.txt lines %d-%d ----' % (a, b))
    blocks += static[a - 1:b]
    blocks.append('')
code = '\n'.join(l.split('   # web upload')[0] for l in blocks) + '\n'
hl = [i + 1 for i, l in enumerate(code.split('\n')) if 'platform_check_image_ioe() {' in l
      or 'mtd -j "$CONF_TAR" write' in l or '/sbin/sysupgrade %s' in l or l.strip() == '0'
      or 'image_size -ge' in l]
specs.append({
    'output': str(IMG / '3.png'), 'lang': 'text', 'start_line': 1, 'hl_lines': hl,
    'code': code,
    'title': 'Firmware update chain: only a size check (ioe.sh:76-87), then raw mtd write (ioe.sh:214)'})

# 4 ----------------------------------------------------------------------------------------------
mac = file_lines('poc/emu/evidence/mac/transcript.txt')
s = next(i for i, l in enumerate(mac) if l.startswith('12:03:44.598 == tcp'))
e = next(i for i in range(s, len(mac)) if '** RESULT' in mac[i])
a, b = s + 1, e + 1
code = '\n'.join(mac[s:e + 1]) + '\n'
hl = [a + i for i, l in enumerate(mac[s:e + 1])
      if '-> 476t*_f0%g09y' in l or 'uid=0(root)' in l or 'root:$1$' in l or '35: ' in l or '** RESULT' in l]
specs.append({
    'output': str(IMG / '4_emulation.png'), 'lang': 'text', 'start_line': a, 'hl_lines': hl,
    'code': code,
    'title': 'QEMU full-system, vendor telnetd: root login with the hard-coded password (mac/transcript.txt)'})

# 5 ----------------------------------------------------------------------------------------------
out = []


def add(rel, section, start, end, skip_noise=True):
    """Verbatim lines from one transcript section (one telnet session log)."""
    lines = file_lines(rel)
    h = next(i for i, l in enumerate(lines) if l.startswith('==== ' + section))
    stop = next((i for i in range(h + 1, len(lines)) if lines[i].startswith('==== ')), len(lines))
    s = next(i for i in range(h, stop) if start in lines[i])
    e = next(i for i in range(s, stop) if end in lines[i])
    out.append('---- %s  [%s] ----' % (rel.replace('poc/emu/evidence/', ''), section))
    out.extend(l for l in lines[s:e + 1] if not (skip_noise and noise(l)))


macr = 'poc/emu/evidence/mac/transcript.txt'
add(macr, '3_admin_change_and_reboot.log', "-> echo 'root:B10-24-Admin-Set-Pw-2026' | chpasswd",
    '** RESULT: admin ran chpasswd')
add(macr, '3b_login_hardcoded_after_change.log', '-> 476t*_f0%g09y',
    '** RESULT: root / hard-coded password after admin change')
add(macr, '3c_reboot.log', '-> reboot -f', '** SENT reboot -f')
add(macr, '3d_login_hardcoded_after_reboot.log', '-> 476t*_f0%g09y',
    '** RESULT: root / hard-coded password after reboot')
add(macr, '3e_login_admin_pw_after_reboot.log', '-> B10-24-Admin-Set-Pw-2026',
    '** RESULT: root / admin password after reboot')
out.append('---- driver log: mac.run.log ----')
out += [l.split(' ', 1)[1] for l in file_lines('poc/emu/evidence/mac.run.log')
        if 'reboot:' in l or 'after reboot:' in l]
nom = 'poc/emu/evidence/nomac/transcript.txt'
add(nom, '1_no_login_shell.log', '== tcp', '<- uid=0(root) gid=0(root)', skip_noise=False)
add(nom, '1_no_login_shell.log', '-> ps w | grep', '** rc=0 : ps w')
add(nom, '1_no_login_shell.log', '-> grep -n "telnetd"', '** rc=0 : grep -n', skip_noise=False)
add(nom, '1_no_login_shell.log', '** RESULT: root shell, no login asked', '** RESULT: root shell, no login asked',
    skip_noise=False)
code = '\n'.join(out) + '\n'
hl = [i + 1 for i, l in enumerate(out) if any(k in l for k in (
    '-> echo', "password for 'root' changed", '** RESULT', '-> reboot -f', '-> 476t*_f0%g09y',
    '-> B10-24-Admin-Set-Pw-2026', 'Login incorrect', 'after reboot:', 'uid=0(root)', 'telnetd -l /bin/sh'))]
specs.append({
    'output': str(IMG / '5_emulation.png'), 'lang': 'text', 'start_line': 1, 'hl_lines': hl,
    'code': code,
    'title': 'QEMU full-system: admin password lost after reboot; invalid-MAC boot gives a root shell with no login'})

for n, sp in enumerate(specs, 1):
    sp['output'] = str(Path(sp['output']).resolve())
    assert sp['output'].endswith('.png')
    longest = max(len(l) for l in sp['code'].split('\n'))
    spec_path = RD / '_work' / 'shots' / ('spec_%d.json' % n)
    spec_path.parent.mkdir(parents=True, exist_ok=True)
    spec_path.write_text(json.dumps(sp, ensure_ascii=False), encoding='utf-8')
    r = subprocess.run([str(PY), str(SHOT), str(spec_path)], capture_output=True, text=True)
    print('shot %d rc=%d lines=%d longest=%d hl=%s | %s' % (
        n, r.returncode, len(sp['code'].split('\n')), longest, sp['hl_lines'],
        (r.stdout + r.stderr).strip().splitlines()[-1][:120] if (r.stdout + r.stderr).strip() else ''))
    for side in (Path(sp['output']).with_suffix('.html'),):
        if side.exists():
            os.remove(side)
print(sorted(p.name for p in IMG.iterdir()))
