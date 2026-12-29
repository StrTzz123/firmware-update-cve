#!/usr/bin/env python3
"""Derive the screenshot excerpts of the B04-08 report from the raw logs.

An excerpt is a line selection of the raw evidence files; no line is reworded.  The only
edits are: CR bytes / ANSI colour codes of the serial logs removed, leading blanks of
`ps` and HTML lines removed, blank lines dropped, five HTML boilerplate lines of the
response body dropped (`<!DOCTYPE html>`, `<html>`, `<head>`, `<title>`), trailing blank
lines dropped, and separator lines starting with "---" inserted (annotations of this
script).  Line numbers printed on a screenshot are the line numbers of the excerpt file.

Reads   poc/logs/verify_static.txt            (output of poc/verify_static.sh)
        poc/logs/emu/run/transcript.txt       (output of poc/emu/reproduce.sh)
        poc/logs/emu/run/*.stdout, console.log, observer.log
Writes  poc/logs/excerpt_<n>_*.txt            (the text rendered into image/<n>_*.png) and,
        with --shots DIR, one spec per excerpt for tools/shot/shot.py.

usage: make_excerpts.py [--logs poc/logs] [--shots DIR]
"""
import argparse
import json
import re
from pathlib import Path

IMAGE = {1: '1_default_credentials.png', 2: '2_auth_services.png', 3: '3_update_path.png',
         4: '4_emulation_http.png', 5: '5_emulation_ssh.png'}
TITLE = {
    1: 'etc/shadow:1-2, etc/passwd:1-2 + same-salt MD5-crypt recomputation '
       '(poc/logs/verify_static.txt L24-L38)',
    2: 'etc/config/http.conf, etc/config/uhttpd, etc/rc.d, etc/config/dropbear '
       '(poc/logs/verify_static.txt L41-L76)',
    3: 'www/cgi-bin/system-firmware.has:7-14,116-131; sbin/sysupgrade:190-192; '
       'lib/upgrade/platform.sh:210-215',
    4: 'Full-system QEMU, live vendor uhttpd: 401 / 200 (root:dragino) / 200 (admin:dragino) / 401 '
       '(poc/logs/emu/run/transcript.txt)',
    5: 'Same VM: vendor init starts uhttpd+dropbear; dropbear accepts root/dragino '
       '(console/observer/transcript logs)',
}
BOILERPLATE = re.compile(r'^(<!DOCTYPE html>|</?html.*>|</?head>|</?title>|LoRa Gateway</title>)$')
RULES = {
    1: [r'^\s+[12]\s+(root|admin):', r'^\$1\$(MAkVl34c\$9eLo|LUZRGIy6\$qVT4)'],
    2: [r'^\s+[12]\s+/cgi-bin:', r"option 'config' '/etc/config/http\.conf'",
        r"list listen_http '0\.0\.0\.0:80'", r'rc\.d/S50(uhttpd|dropbear)', r'(PasswordAuth|RootPasswordAuth)'],
    3: [r'cp \$savedfile /tmp/flash\.bin', r'sysupgrade_image_check=', r'^\s+117\s', r'^\s+127\s',
        r'^\s+21[1-5]\s'],
    4: [r'^HTTP/1\.1 (401|200)', r'Firmware: lgw-', r'^You uploaded a file named', r'^The file is \d+'],
    5: [r'/usr/sbin/(uhttpd -f|dropbear -F) ', r'^(\[stderr\] )?Authenticated to .* using "password"',
        r'^uid=0\(root\)', r'Permission denied \(publickey,password\)'],
}


def lines_of(path, ansi=False):
    text = path.read_bytes().decode('utf-8', 'replace').replace('\r\n', '\n')
    if ansi:
        text = re.sub(r'\x1b\[[0-9;]*m', '', text)
    return text.split('\n')


def between(lines, start, end=None):
    """Lines from the first match of `start` up to (not including) the first following match
    of `end`, or up to the end of the file when `end` is None."""
    i = next(k for k, l in enumerate(lines) if re.search(start, l))
    j = len(lines) if end is None else next(k for k in range(i + 1, len(lines)) if re.search(end, lines[k]))
    return lines[i:j]


def first(lines, pattern, strip=False):
    """First matching line; empty list when the sampler did not catch it (timing varies per boot)."""
    hit = next((l for l in lines if re.search(pattern, l)), None)
    if hit is None:
        return []
    return [hit.strip() if strip else hit]


def compact(block):
    """Drop blank and boilerplate lines."""
    return [l for l in block if l.strip() and not BOILERPLATE.match(l.strip())]


def trim(block):
    while block and not block[-1].strip():
        block = block[:-1]
    while block and not block[0].strip():
        block = block[1:]
    return block


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logs', type=Path, default=Path(__file__).resolve().parents[1] / 'logs')
    ap.add_argument('--shots', type=Path)
    a = ap.parse_args()
    logs = a.logs.resolve()
    run = logs / 'emu' / 'run'
    static = lines_of(logs / 'verify_static.txt')
    transcript = lines_of(run / 'transcript.txt')
    console = lines_of(run / 'console.log', ansi=True)
    observer = lines_of(run / 'observer.log', ansi=True)
    upload = lines_of(run / '04-admin-default-upload-dummy.stdout')

    ex = {}
    ex[1] = trim(between(static, r'^### etc/shadow:1-2', r'^===== 2\.'))
    ex[2] = trim(between(static, r'^### etc/config/http\.conf:1-2', r'^### www/cgi-bin/system-general'))
    ex[3] = trim(between(static, r'^### www/cgi-bin/system-firmware\.has:7-14',
                         r'^### www/cgi-bin/system-firmware\.has:46-55')) + [''] \
        + trim(between(static, r'^### www/cgi-bin/system-firmware\.has:116-131',
                       r'^### lib/upgrade/fwtool\.sh')) + [''] \
        + trim(between(static, r'^### lib/upgrade/platform\.sh:210-215',
                       r'^### lib/upgrade/platform\.sh:441-443'))

    # HTTP probes 1-3 and 5 complete; probe 4 (dummy upload) up to its status line, then the
    # decisive lines of the raw response body and the exit line.
    ex[4] = compact(between(transcript, r'^# 1\) no credentials', r'^# 4\) same default session'))
    p4 = between(transcript, r'^# 4\) same default session', r'^# 5\) control')
    ex[4] += compact(p4[:next(k for k, l in enumerate(p4) if l.startswith('HTTP/1.1 200 OK')) + 1])
    body = between(upload, r'You uploaded a file named', r'The SHA256 checksum is')
    sha = next(k for k, l in enumerate(upload) if 'The SHA256 checksum is' in l)
    ex[4] += ['--- raw response body of probe 4 (04-admin-default-upload-dummy.stdout) ---']
    ex[4] += [l.strip() for l in body + [upload[sha]] if l.strip() and l.strip() != '<br>']
    ex[4] += [l for l in p4 if l.startswith('[exit')] + compact(between(transcript, r'^# 5\) control',
                                                                       r'^# 6\) dropbear/SSH'))

    ex[5] = ['--- console.log (ttyS0) ---']
    for p in (r'\[lab\] exec original /sbin/init', r'procd: - init -'):
        ex[5] += first(console, p)
    ex[5] += ['--- observer.log (ttyS1, state sampler in the guest; ps columns, leading blanks removed) ---']
    for p in (r'pid1: procd', r'rc\.d/S50uhttpd boot', r'/usr/sbin/uhttpd -f -h /www',
              r'rc\.d/S50dropbear boot', r'dropbearkey -t rsa', r'/usr/sbin/dropbear -F -P'):
        ex[5] += first(observer, p, strip=True)
    ex[5] += [''] + compact(between(transcript, r'^# 6\) dropbear/SSH'))

    shots = a.shots.resolve() if a.shots else None
    if shots:
        shots.mkdir(parents=True, exist_ok=True)
    for n, body in ex.items():
        path = logs / f'excerpt_{n}_{IMAGE[n].split("_", 1)[1][:-4]}.txt'
        path.write_text('\n'.join(body) + '\n')
        hl = [i + 1 for i, l in enumerate(body) if any(re.search(p, l) for p in RULES[n])]
        print(f'{path.name}: {len(body)} lines, highlighted {hl}')
        if shots:
            (shots / f'{n}.json').write_text(json.dumps({
                'output': str(logs.parent.parent / 'image' / IMAGE[n]), 'lang': 'text', 'start_line': 1,
                'hl_lines': hl, 'title': TITLE[n], 'code_file': str(path)}, indent=2) + '\n')


if __name__ == '__main__':
    main()
