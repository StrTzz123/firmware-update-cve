#!/usr/bin/env python3
"""Render the report screenshots from real evidence with tools/shot/shot.py (B11-18).

Usage: python3 -I make_shots.py <report_dir> <_work dir>
Sources: <work>/shotsrc/*.txt (disasm.py output, VA = file offset + 0x8000),
         <work>/emu/{transcript.txt,guest_evidence.txt,qemu.cmd,shim.txt}  (poc/emu_upgraded_login.py),
         <work>/emu/unicorn_login.txt                                      (poc/emu_login_check.py),
         <work>/parts/Install.lua (member of the update package).
"""
import json, re, subprocess, sys
from pathlib import Path

SHOT = str(Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py')
rd, w = Path(sys.argv[1]), Path(sys.argv[2])
spec_dir = w / 'shotspec'
spec_dir.mkdir(exist_ok=True)
(rd / 'image').mkdir(exist_ok=True)


def clean(s):
    return re.sub(r'\x1b\[[0-9;]*[A-Za-z]', '', s).replace('\r', '')


def lines_of(path):
    return [clean(l) for l in Path(path).read_text(errors='replace').split('\n')]


def find(lines, needle, nth=0):
    hits = [i + 1 for i, l in enumerate(lines) if needle in l]
    return hits[nth]


def shot(name, title, code_lines, hl, lang, start_line=1):
    spec = {'output': str(rd / 'image' / name), 'lang': lang, 'start_line': start_line,
            'hl_lines': hl, 'title': title, 'code': '\n'.join(code_lines) + '\n'}
    sp = spec_dir / (name.replace('.png', '.json'))
    sp.write_text(json.dumps(spec, ensure_ascii=False, indent=1))
    subprocess.run([sys.executable, '-I', SHOT, str(sp)], check=True)
    print(name, 'lines=%d hl=%s' % (len(code_lines), hl))


# 1. the hard-coded credential check (vendor machine code)
L = lines_of(w / 'shotsrc/login.txt')
a, b = find(L, '0x00136400'), find(L, '0x00136428')
shot('1.png', 'romfs /bin/busybox (applet upgraded) VA 0x136394-0x13642c (file offset = VA-0x8000): '
     'strcmp(user,"dahua") && strcmp(password,"dahua") -> 0x136cf8 -> "Login success!"', L[:b], [a, b - 1], 'text')

# 2. the listener: INADDR_ANY:3800
L = lines_of(w / 'shotsrc/bind.txt')
shot('2.png', 'romfs /bin/busybox (applet upgraded) VA 0x135a4c-0x135ad4: sockaddr_in {AF_INET, port 0x0ed8 = 3800, '
     'INADDR_ANY}; bind(); listen(5)', L, [[find(L, '0x00135a4c'), find(L, '0x00135a6c')],
                                          find(L, '0x00135aac'), find(L, '0x00135ad0')], 'text')

# 3. full-system QEMU: live PoC against the daemon (host transcript + daemon serial messages + guest evidence)
tr = [l for l in lines_of(w / 'emu/transcript.txt') if l.strip()]
ev = [l for l in lines_of(w / 'emu/guest_evidence.txt')]
shim = [l for l in lines_of(w / 'emu/shim.txt') if l.strip()]
import shlex, textwrap
home = str(Path.home())
cmd = lines_of(w / 'emu/qemu.cmd')[0].replace(home + '/FirmwareUpdateAudit/cve_reports/Bosch_Security/DIVAR_network__B11-18', '<report_dir>')
cmd = textwrap.wrap(cmd, 150, break_long_words=False, break_on_hyphens=False,
                    subsequent_indent='#     ', drop_whitespace=False)
t1 = [i for i, l in enumerate(tr) if l.startswith('[test1')]
t3 = [i for i, l in enumerate(tr) if l.startswith('[test3')]
t6 = [i for i, l in enumerate(tr) if l.startswith('[test6')]
def block(start_idx):
    out = [tr[start_idx]]
    i = start_idx + 1
    while i < len(tr) and tr[i].startswith('    '):
        out.append(tr[i])
        i += 1
    return out


T = ['# $ ' + cmd[0]] + cmd[1:] + \
    ['#    (qemu-system-arm 10.2.1, TCG; kernel vmlinuz-6.1.0-50-armmp; the vendor romfs-x.squashfs.img is the initramfs;',
     '#     the guest init /lab/start runs the vendor /bin/upgraded with stdout on the serial console)',
     '# emulation copy of /bin/busybox (hardware shim only, auth/protocol code unmodified):'] + \
    ['    ' + shim[1], '    ' + shim[2]] + \
    ['# --- poc/emu_upgraded_login.py : host side (replies as hex) + daemon messages on the guest serial console ---'] + \
    tr[:1] + block(t1[0]) + block(t1[1]) + block(t1[2]) + block(t1[3]) + block(t1[4]) + \
    block(t3[0]) + block(t3[1]) + block(t3[2]) + block(t3[3]) + block(t3[4]) + block(t3[5]) + \
    block(t6[0]) + block(t6[1]) + block(t6[2]) + block(t6[3]) + \
    ['# --- guest shell after the test ---', '# $ netstat -lnt'] + \
    [l for l in ev if l.startswith(('Active Internet', 'Proto ', 'tcp '))] + \
    ['# $ ps | grep upgraded'] + [l for l in ev if 'upgraded' in l and 'grep' not in l]
shot('3_emulation.png', 'Full-system QEMU (armv7l), poc/emu_upgraded_login.py: real replies of the vendor upgrade daemon on TCP 3800 and its '
     'own console output - dahua/dahua is accepted, other credentials are refused', T,
    [[find(T, 'step 1: login user=root'), find(T, 'step 1: login user=root')],
     [find(T, 'step 1: login user=dahua pass=dahua'), find(T, "Can't find any challenge pid")],
     [find(T, 'Received : 64'), find(T, 'Received : 64')],
     find(T, '0.0.0.0:3800'), find(T, 'Please login first')], 'text')

# 4. function-level emulation of the pristine vendor code (Unicorn)
L = lines_of(w / 'emu/unicorn_login.txt')
end = find(L, 'LOGIN REFUSED')
shot('4_emulation.png', 'poc/emu_login_check.py - Unicorn ARM executing the UNMODIFIED vendor busybox (sha256 7d1357d7...) from 0x136394: '
     'dahua/dahua vs dahua/wrongps1', L[:end], [[find(L, 'Login success!'), find(L, 'LOGIN SUCCESS')],
                                                 [find(L, 'not the hard-coded pair'), find(L, 'LOGIN REFUSED')]], 'text')

# 5. the install script shipped in the package: CRC32 only, fail-open
il = Path(w / 'parts/Install.lua').read_text(errors='replace').split('\n')
shot('5.png', 'Install.lua:158-176 (member of DIVAR_network_V3.0.0.R.20190709.bin): crc32check() - missing file / missing mtd API -> '
     'return 1 (pass); no signature step', il[157:176], [[162, 165], [168, 175]], 'lua', 158)
