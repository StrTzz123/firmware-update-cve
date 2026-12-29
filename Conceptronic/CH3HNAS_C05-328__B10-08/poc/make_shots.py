#!/usr/bin/env python3
"""Render the B10-08 report screenshots with tools/shot/shot.py from the real vendor files and the real PoC transcript.

usage: make_shots.py <report_dir> <path to shot.py> [image names to render, e.g. 5_emulation.png]
Reads emulation_evidence/static/* and emulation_evidence/poc-run/transcript.txt, writes image/1..5.png.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

R = Path(sys.argv[1])
shot = sys.argv[2]
only = sys.argv[3:]
S = R / 'emulation_evidence/static'
tr = (R / 'emulation_evidence/poc-run/transcript.txt').read_text(encoding='latin1').split('\n')
setup = (S / 'setup.cgi').read_text(encoding='latin1').split('\n')
ajax = (S / 'ajax.js').read_text(encoding='utf-8-sig').split('\n')


def lines(src, a, b):
    return '\n'.join(src[a - 1:b]) + '\n'


# ---- parse the transcript into request entries -------------------------------------------------------
# entry: name -> dict(line=<request line with the status merged in>, bodies=<ordered list of (label, [lines])>)
entries = {}
order = []
for l in tr:
    if re.match(r'\[\d\d:\d\d:\d\d\] \S+: (GET|POST) ', l):
        name = l.split('] ', 1)[1].split(': ', 1)[0]
        e = dict(line=re.sub(r'&\d{13}(?=&|$)', '&<ms>', l), status=None, bodies=[], cur=None)
        entries[name] = e
        order.append(name)
    elif not order:
        continue
    else:
        e = entries[order[-1]]
        if l.startswith('    -> HTTP'):
            e['status'] = '  ' + l.strip()[2:].replace('HTTP/1.0 ', '')   # "-> 200 OK in 0.52 s, 759 body bytes"
        elif l.startswith('    ---- ') and l.endswith(' ----'):
            e['cur'] = (l.strip()[5:-5].split(': response body', 1)[0], [])
            e['bodies'].append(e['cur'])
        elif l.startswith('    | '):
            e['cur'][1].append(l)
assert len(order) == len(set(order)) == 18, order
for e in entries.values():
    assert e['status'] and all(b[1] for b in e['bodies']), e


def req(name):
    """Request line (with status) plus the non-boilerplate note/header lines recorded for it."""
    e = entries[name]
    return [e['line'] + e['status']]


def notes(name):
    i = tr.index(next(l for l in tr if l.startswith('[') and (' ' + name + ': ') in l))
    out = []
    for l in tr[i + 1:]:
        if l.startswith('    -> HTTP'):
            break
        if 'no Cookie header' in l:
            continue
        out.append(l)
    return out


def body(name, label):
    for lab, ls in entries[name]['bodies']:
        if lab == label:
            return ls
    raise KeyError((name, label))


def cut(ls, n, tail=2):
    """First n and last `tail` lines of a body block with an ellipsis line in between (nothing else is changed)."""
    return ls[:n] + ['    | ...'] + ls[-tail:]


head = ['# Emulated CH3HNAS 2.4.11 (QEMU virt, vendor userspace); real transcript: emulation_evidence/poc-run/transcript.txt',
        '# Plain HTTP client on the forwarded port 127.0.0.1:<port> -> 192.168.0.35:80. No Cookie, no Authorization, no login.']
text4 = head + req('01_gate_no_token') + notes('01_gate_no_token') + body('01_gate_no_token', 'no token') \
    + req('02_gate_token_no_cookie') + notes('02_gate_token_no_cookie') + body('02_gate_token_no_cookie', 'token, no cookie (no package uploaded yet -> vendor answers "no")') \
    + req('03_login_cgi_webmaster') + notes('03_login_cgi_webmaster') + body('03_login_cgi_webmaster', 'stored web credentials') \
    + req('upload_forged') + notes('upload_forged') + body('upload_forged', 'upload') \
    + req('decompression_forged') + body('decompression_forged', 'Decompression')
# run_poc.py sends the three upgrade requests back to back and records their bodies afterwards, so in the transcript
# all three body blocks sit under the third request; each is shown below its own request line.
text5 = ['# Same run. "[lab flashcp stand-in]" = documented lab stand-in: the real vendor flashcp runs first, fails only because',
         '# the VM has no /dev/mtdN, and that failure is then emulated as a successful write (setup.cgi itself is unmodified).'] \
    + req('kernel_upgrade_forged') + body('filesystem_upgrade_forged', 'kernel') \
    + [''] + req('bootfs_upgrade_forged') + cut(body('filesystem_upgrade_forged', 'bootfs'), 4) \
    + [''] + req('filesystem_upgrade_forged') + cut(body('filesystem_upgrade_forged', 'filesystem'), 4) \
    + ['', '# Control 1: forged kernel image, but the vendor uImage.md5sum left in the package (MD5 mismatch)'] \
    + req('kernel_upgrade_tampered') + body('kernel_upgrade_tampered', 'Kernel_upgrade') \
    + ['', '# Control 2: bootfs image of another model - the vendor model comparison answers "fail"'] \
    + req('decompression_othermodel') + cut(body('kernel_upgrade_othermodel', 'Decompression'), 1, 2) \
    + req('kernel_upgrade_othermodel') + body('kernel_upgrade_othermodel', 'Kernel_upgrade') \
    + ['', '# Control 3: same package plus a directory entry "model" in the tar: the verdict file cannot be written or read'] \
    + req('decompression_bypass') + cut(body('kernel_upgrade_bypass', 'Decompression'), 1, 3) \
    + req('kernel_upgrade_bypass') + cut(body('kernel_upgrade_bypass', 'Kernel_upgrade'), 4)
for t in (text4, text5):
    for l in t:
        assert len(l) <= 160, (len(l), l)


def hl(text, pred):
    return [k + 1 for k, l in enumerate(text) if pred(l)]


specs = [
    dict(n='1.png', lang='bash', start=44, hl=[[44, 49], [53, 55]],
         title='bootfs:/var/www/cgi-bin/setup.cgi:44-55 - the only server-side check of the CGI: a hard-coded string as last query field',
         code=lines(setup, 44, 55)),
    dict(n='2.png', lang='bash', start=530, hl=[[534, 536], [539, 540]],
         title='bootfs:/var/www/cgi-bin/setup.cgi:530-548 - Kernel_upgrade: MD5 of the image vs. the .md5sum file from the same uploaded tar, then flashcp',
         code=lines(setup, 530, 548)),
    dict(n='3.png', lang='javascript', start=57, hl=[62],
         title='bootfs:/var/www/ajax.js:57-63 - the firmware itself appends the constant token to every CGI request',
         code=lines(ajax, 57, 63)),
    dict(n='4_emulation.png', lang='text', start=1,
         hl=hl(text4, lambda l: 'document.cookie' in l or l.endswith('| no') or 'admin:admin' in l
               or 'firmware_upgrade.htm?path' in l or 'mount shim' in l),
         title='Emulation (1): token gate, credentials, unauthenticated upload and Decompression - real transcript',
         code='\n'.join(text4) + '\n'),
    dict(n='5_emulation.png', lang='text', start=1,
         hl=hl(text5, lambda l: l.rstrip().endswith('| -finish-') or l.rstrip().endswith('| error')
               or 'source file md5: 114664fc' in l or 'model/' in l),
         title='Emulation (2): forged images handed to the flash writer, MD5 / model-check controls and the fail-open bypass - real transcript',
         code='\n'.join(text5) + '\n'),
]
(R / '_work/shots').mkdir(parents=True, exist_ok=True)
for s in specs:
    if only and s['n'] not in only:
        continue
    spec = dict(output=str(R / 'image' / s['n']), lang=s['lang'], start_line=s['start'], hl_lines=s['hl'],
                title=s['title'], code=s['code'])
    sj = R / '_work/shots' / (s['n'] + '.json')
    sj.write_text(json.dumps(spec))
    r = subprocess.run(['python3', shot, str(sj)], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-400:])
    (R / 'image' / (s['n'][:-4] + '.html')).unlink(missing_ok=True)
