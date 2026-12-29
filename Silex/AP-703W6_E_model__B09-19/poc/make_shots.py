#!/usr/bin/env python3
"""Collect the evidence excerpts of the report from real files and render image/N.png with
tools/shot/shot.py.  The excerpts are kept verbatim in poc/evidence/*.txt.

usage: python3 make_shots.py <report_dir> <rootfs_dir> <emulation_run_dir>
  <rootfs_dir>         extracted SquashFS root of the firmware (extract.sh)
  <emulation_run_dir>  output dir of run_poc.sh (guest.log, console.log, poc_lan_stdout.log, ...);
                       pass a non-existing path to render the static images only
"""
import json, re, subprocess, sys
from pathlib import Path

R, ROOTFS, RUN = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
EV, IMG = R / 'poc' / 'evidence', R / 'image'
EV.mkdir(parents=True, exist_ok=True)
IMG.mkdir(exist_ok=True)
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
PY = str(Path.home() / '.conda/envs/iotverify/bin/python')
LIB = ROOTFS / 'usr/lib/libsxsys.so.2.0'


def disasm(start, end):
    out = subprocess.run([PY, '-I', str(R / 'poc/disasm_libsxsys.py'), str(LIB), start, end],
                         capture_output=True, text=True, check=True).stdout
    return out.rstrip('\n').split('\n')


def lines_of(path, ranges):
    src = Path(path).read_text(errors='replace').split('\n')
    out = []
    for a, b in ranges:
        if out:
            out.append('        ...')
        out += [f'{n:5d}  {src[n - 1]}' for n in range(a, b + 1)]
    return out


def idx(block, needle, occurrence=1):
    """line number (1-based) of the n-th line of `block` that contains `needle`"""
    seen = 0
    for i, line in enumerate(block, 1):
        if needle in line:
            seen += 1
            if seen == occurrence:
                return i
    raise SystemExit(f'not found: {needle!r} in block')


def render(name, lang, title, code_lines, hl):
    code = '\n'.join(l.rstrip() for l in code_lines)
    for l in code_lines:
        assert len(l) <= 118, (len(l), l)
    (EV / name.replace('.png', '.txt')).write_text(code + '\n')
    spec = {'output': str(IMG / name), 'lang': lang, 'start_line': 1, 'hl_lines': hl, 'title': title, 'code': code}
    (EV / name.replace('.png', '.spec.json')).write_text(json.dumps(spec, indent=1) + '\n')
    res = subprocess.run(['python3', str(SHOT), str(EV / name.replace('.png', '.spec.json'))],
                         capture_output=True, text=True)
    line = next((l for l in (res.stdout + res.stderr).split('\n') if 'WROTE' in l), '')
    print(name, '->', line.strip() or (res.stdout + res.stderr)[-300:])
    for side in (IMG / name.replace('.png', '.html'),):
        side.unlink(missing_ok=True)


# ---------------------------------------------------------------- 1. the parser: only gate = sum16
body = disasm('0xe4e4', '0xe5dc')
head = [
    '# /usr/lib/libsxsys.so.2.0 (aarch64)  firm_parse_data @ 0xe3b0 -- capstone listing, PLT/strings annotated',
    '# x19 = running strip counter   [x29,#0xa4] = strip flash address   [x29,#0xa8] = strip data length',
    '# [x29,#0xb0] = malloc\'d strip data (as read from the file)   [x29,#0xb8] = sum16 from the strip trailer',
    '# [x29+0x98]  = fixed 8-byte XOR table 9f c3 f3 bc 8a cc e5 d7',
]
block = head + body + ['        ...'] + disasm('0xe8c0', '0xe8d4')
a = lambda needle, occ=1: idx(block, needle, occ)
render('1.png', 'text',
       'libsxsys.so.2.0 firm_parse_data 0xe4e4-0xe5d8: 16-bit additive sum is the only integrity check, '
       'then fixed-XOR + open/lseek/write', block,
       [[a(' e4f8:'), a(' e518:')], [a(' e51c:'), a(' e52c:')], a(' e5cc:'), a(' e8c0:'), a(' e8d0:')])

# ---------------------------------------------------------------- 2. default credentials
def sh(cmd):
    return subprocess.run('cd %s && %s' % (json.dumps(str(ROOTFS)), cmd), shell=True, capture_output=True,
                          text=True).stdout.rstrip('\n').split('\n')


cred = (['$ sha256sum usr/lib/libsxsys.so.2.0 usr/sbin/sxcgi usr/sbin/sxfirmparse']
        + sh('sha256sum usr/lib/libsxsys.so.2.0 usr/sbin/sxcgi usr/sbin/sxfirmparse')
        + ['', '$ head -2 etc/shadow'] + sh('head -2 etc/shadow')
        + ['', "$ grep -n -E 'ROOT_PASSWORD|ACCESS_.*_(SSH|HTTP)=' etc/default/AP-703W6_Em_default.conf"]
        + sh("grep -n -E 'ROOT_PASSWORD|ACCESS_.*_(SSH|HTTP)=' etc/default/AP-703W6_Em_default.conf")
        + ['', '$ cat etc/inittab | tail -1'] + sh('cat etc/inittab | tail -1'))
render('2.png', 'text',
       'Firmware defaults: etc/shadow (root without password) and etc/default/AP-703W6_Em_default.conf:3,32-35 '
       '(empty web password, SSH + HTTP enabled on wired and wireless)', cred,
       [idx(cred, 'root::'), idx(cred, '3:ROOT_PASSWORD='), [idx(cred, '32:ACCESS_WIRED_SSH'),
                                                         idx(cred, '35:ACCESS_WIRELESS_HTTP')], idx(cred, 'ttyMSM0')])

# ---------------------------------------------------------------- 5. second locations: header check + flash hook
b1 = disasm('0xe024', '0xe054')
b2 = disasm('0xe054', '0xe0e8')
firm = lines_of(ROOTFS / 'etc/init.d/firmware', [(118, 126), (173, 179)])
blk = (['# /usr/lib/libsxsys.so.2.0  firm_check_head @ 0xe020 -- only ".VUP" magic and the model string are compared'] + b1
       + ['        ...'] + b2
       + ['', '# /etc/init.d/firmware (vendor init script; stop() runs at reboot/shutdown after an upload)'] + firm)
a = lambda needle, occ=1: idx(blk, needle, occ)
render('5.png', 'text',
       'firm_check_head 0xe024-0xe0e4 (no version, no signature) and /etc/init.d/firmware:118-126,178 '
       '(staged 0:APPSBL/rootfs/0:WIFIFW are flashed by 4-byte magic only)', blk,
       [[a(' e024:'), a(' e050:')], [a(' e06c:'), a(' e070:')], [a(' e0d4:'), a(' e0e4:')],
        [a(' 121  '), a(' 126  ')], a(' 178  ')])


# ---------------------------------------------------------------- 3./4. emulation
def section(text, first, last):
    """lines of `text` from the first line containing `first` up to the first later line containing `last`"""
    ls = text.split('\n')
    i = next(n for n, l in enumerate(ls) if first in l)
    j = next(n for n in range(i, len(ls)) if last in ls[n])
    return ls[i:j + 1]


def wrap(line, width=112, cont='        '):
    out = []
    while len(line) > width:
        cut = line.rfind(' ', 0, width)
        cut = width if cut < width // 2 else cut
        out.append(line[:cut])
        line = cont + line[cut:].lstrip()
    out.append(line)
    return out


def pick(lines, patterns):
    """keep the lines that match one of the (regex) patterns, in order"""
    out = []
    for l in lines:
        if any(re.search(x, l) for x in patterns):
            out.append(l.rstrip())
    return out


def load(name):
    f = RUN / name
    return f.read_bytes().decode('latin1').replace('\r\n', '\n').replace('\r', '').split('\n') if f.exists() else []


def http_summary(raw):
    """status line + decisive body lines of a saved raw HTTP response"""
    if not raw:
        return ['(no response captured)']
    head, _, body = '\n'.join(raw).partition('\n\n')
    st = head.split('\n')[0]
    keep = [x.strip() for x in body.split('\n') if re.search(r"auth = |menu\.htm|Updating the firmware|"
                r"automatically reboot|Send file error|fileupload|Invalid|Failed", x)]
    return [st] + [re.sub(r'&(nbsp;|\s)+', ' ', x).strip() for x in keep[:3]]


if RUN.exists() and (RUN / 'guest.log').exists():
    g = [l for l in load('guest.log') if not l.startswith('=== ') and not re.match(r'^\d+\.\d+ \d+\.\d+$', l)]
    con = load('console.log')
    lan = load('poc_lan_stdout.log')
    (EV / 'emulation_guest_full.log').write_text('\n'.join(g) + '\n')
    (EV / 'emulation_console_full.log').write_text('\n'.join(con) + '\n')
    (EV / 'emulation_lan_driver_stdout.log').write_text('\n'.join(lan) + '\n')
    for extra in ('01_login_page.raw', '02_prelogin_firm_page.raw', '03_login_empty_password.raw',
                  '04_firm_page_after_login.raw', '05_upload_forged.raw'):
        f = RUN / extra
        if f.exists():
            (EV / ('lan_' + extra)).write_bytes(f.read_bytes()[:1600] + b'\n... (body truncated)\n')
    for extra in ('cmd.txt', 'run.log'):
        f = RUN / extra
        if f.exists():
            (EV / ('vm_' + extra)).write_bytes(f.read_bytes())
    pre = [
        '# Lab VM: qemu-system-aarch64 -M virt -cpu cortex-a53 -accel tcg -m 1024M, Debian 6.1.0-50-arm64 kernel,',
        '# the vendor squashfs userland of AP-703W6_Em.bin 2.2.0 as RAM root (lighttpd, sxcgi, sxfirmparse unmodified).',
        '# Lab substitutions only: stand-in /proc/mtd (QEMU virt has no NAND), /lab/poc/*.bin test images.',
        '# ---- in-guest driver (poc/emu/pocwatch): vendor curl 7.66.0 -> vendor lighttpd 1.4.54 -> /usr/sbin/sxcgi',
    ]
    pats = [r'\[poc\] boot_progress', r'^tcp .*:80 ', r'--- 2\. ', r"auth = 'NG'", r'window\.top\.location\.href = "/login\.htm',
            r'--- 3\. ', r'Failed to login', r'--- 4\. ', r'--- 5\. ', r'--- 6\. ', r'curl exit=\d+ after',
            r'Updating the firmware', r'automatically reboot', r'staged by sxcgi',
            r'^-rw-r--r-- .* (0:APPSBL|0:WIFIFW|rootfs)$', r'U-Boot B09-19 POC', r'^[0-9a-f]{64}  /tmp/firmware/']
    web = list(pre)
    for n, l in enumerate(g):
        if re.search(r'--- (7|8|9)\. ', l):
            break                                   # image 3 ends with the web upload; CLI part is image 4
        if any(re.search(x, l) for x in pats):
            web.append(l.rstrip())
            if re.search(r'--- [2-5]\. ', l):
                web.append(next(x for x in g[n:] if x.startswith('HTTP/')))
    web = [re.sub(r'^\[poc\] ', '', l) for l in web]
    a = lambda needle: idx(web, needle)
    render('3_emulation.png', 'text',
           'Full-system QEMU (aarch64): empty default password opens the update page and the vendor sxcgi stages '
           'the forged image in /tmp/firmware', web,
           [[a("auth = 'NG'"), a("auth = 'NG'")], a('Failed to login'), [a('--- 4. '), a('LOGIN_PASSWORD=<empty>')],
            [a('Updating the firmware'), a('automatically reboot')], a('U-Boot B09-19 POC'),
            a('8a140b99')])

    cli = ['# ---- vendor CLI updater /usr/sbin/sxfirmparse (the path used by /usr/sbin/self_firmup.sh)'] + \
          pick(g, [r'--- 7\. ', r'firm data is brocken', r'cannot parse data', r'sxfirmparse exit=', r'ls: /tmp/fw_bad',
                   r'--- 8\. ', r'^Machine:', r'^Version:', r'info exit=', r'parse exit=', r'^-rw-r--r-- .*root +\d+ .*(0:APPSBL|0:WIFIFW|rootfs)$'])
    # the marker line of step 8 is the second 'U-Boot B09-19 POC' line of the log
    cli += [l for l in g if 'U-Boot B09-19 POC' in l][1:2]
    cli += ['', '# ---- LAN side: host driver poc/emu/poc_web.py -> 127.0.0.1:<fwd> -> vendor lighttpd (raw HTTP transcripts in poc/evidence/)'] + \
           pick(lan, [r'^--- ', r'automatically reboot|Updating the firmware|Send file error|menu\.htm|This page use frame|auth = '])
    reboot = [l for l in con]
    k = next((n for n, l in enumerate(reboot) if 'reboot -> procd shutdown' in l), None)
    if k is not None:
        cli += ['', '# ---- serial console of the guest reboot (procd shutdown -> /etc/init.d/firmware stop)'] + \
               [re.sub(r'\[\s*\d+\.\d+\] ', '', l) for l in reboot[k:]
                if l.strip() and not re.search(r'br-lan|promiscuous|reboot: Restarting', l)][:12]
    cli = [l.replace('[poc] ', '') for l in cli]
    cli = [x for l in cli for x in wrap(l)]
    a = lambda needle, occ=1: idx(cli, needle, occ)
    hl = [[a('--- 7. '), a('cannot parse data')], a('sxfirmparse exit=1'), a('Version:9.9.9'), a('parse exit=0')]
    if any('automatically reboot' in l or 'Send file error' in l for l in cli):
        hl.append(a('Updating the firmware') if any('Updating the firmware' in l for l in cli) else a('Send file error'))
    if any('Updating /tmp/firmware' in l for l in cli):
        hl.append([a('Updating /tmp/firmware'), a('Updating /tmp/firmware', 3)])
    render('4_emulation.png', 'text',
           'Vendor sxfirmparse in the VM: checksum control rejected, forged image accepted (Version:9.9.9); '
           'LAN-side upload; reboot', cli, hl)
