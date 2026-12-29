#!/usr/bin/env python3
"""Turn the raw PoC run logs (<_work>/run/{mac,nomac}/*.log) into readable transcripts.

usage: make_evidence.py <_work/run> <evidence_dir> <sha256_of_zip>

Nothing is invented: every line of the transcripts is taken from the captured RECV/SEND
records (IAC negotiation lines are dropped, terminal echo of the typed command and the
`__RC_n__` marker are removed, the BusyBox ASCII banner is collapsed to one line).
"""
import crypt
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

run = Path(sys.argv[1])
ev = Path(sys.argv[2])
sha = sys.argv[3]
PW = '476t*_f0%g09y'
ADMIN_PW = 'B10-24-Admin-Set-Pw-2026'
LINE = re.compile(r'^\[(\d\d:\d\d:\d\d\.\d{3})\] (\S+) ?(.*)$')


def unprint(s):
    out = []
    i = 0
    while i < len(s):
        if s.startswith('\\r\\n', i):
            out.append('\n')
            i += 4
        elif s.startswith('\\r', i):
            out.append('\n')
            i += 2
        elif s.startswith('\\n', i):
            out.append('\n')
            i += 2
        elif s.startswith('\\e', i):
            out.append('\x1b')
            i += 2
        elif s.startswith('\\x', i):
            out.append(chr(int(s[i + 2:i + 4], 16)))
            i += 4
        else:
            out.append(s[i])
            i += 1
    return ''.join(out)


def clean(text):
    text = re.sub(r'\x1b\[[0-9;]*m', '', text)
    keep = []
    for ln in text.split('\n'):
        ln = ln.rstrip()
        if not ln.strip():
            continue
        # BusyBox ASCII banner: only M, N, $, ., :, =, ', , and spaces
        if re.fullmatch(r"[MN$.:=,', ]+", ln):
            continue
        keep.append(ln)
    return keep


def transcript(path):
    out = []
    pend = []          # [time, text] of RECV records since the last SEND
    last_cmd = None

    def flush():
        if not pend:
            return
        t = pend[0][0]
        text = ''.join(p[1] for p in pend)
        pend.clear()
        if last_cmd:
            text = text.replace(last_cmd + '; echo __RC_$?__', '')
        for ln in clean(unprint(text)):
            if re.fullmatch(r'__RC_\d+__', ln) or ln == last_cmd:
                continue
            out.append('%s <- %s' % (t, ln))

    for raw in path.read_text(encoding='latin1').splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        t, kind, text = m.groups()
        if kind == 'RECV':
            pend.append((t, text))
        elif kind == 'SEND':
            flush()
            cmd = unprint(text).rstrip('\r\n')
            shown = cmd[:-len('; echo __RC_$?__')] if cmd.endswith('; echo __RC_$?__') else cmd
            last_cmd = shown if cmd != shown else None
            out.append('%s -> %s' % (t, shown))
        elif kind in ('CONN', 'NOTE'):
            flush()
            if kind == 'CONN':
                out.append('%s == %s' % (t, text))
            elif not text.startswith('id -> rc='):     # the `uid=...` line itself is kept above
                out.append('%s ** %s' % (t, text))
    flush()
    return out


def observer_key_lines(path):
    out = []
    sec = None
    for raw in path.read_bytes().decode('latin1').replace('\r', '').split('\n'):
        if raw.startswith('[lab]'):
            out.append(raw)
        elif raw.startswith('--- '):
            sec = raw
            out.append(raw)
        elif sec == '--- PS ---' and re.search(r'telnetd|lighttpd|configinit|checkmac|systemconf|configserver', raw):
            out.append(raw.rstrip())
        elif sec == '--- NETSTAT ---' and re.search(r':(23|80) ', raw):
            out.append(raw.rstrip())
        elif sec == '--- macaddr.conf ---':
            out.append(raw)
    return out


def main():
    if ev.exists():
        shutil.rmtree(ev)
    for st in ('mac', 'nomac'):
        d = run / st
        o = ev / st
        o.mkdir(parents=True)
        for name in ('summary.json', 'qemu.cmd'):
            shutil.copyfile(d / name, o / name)
        shutil.copyfile(run / (st + '.run.log'), ev / (st + '.run.log'))
        (o / 'observer-key-lines.txt').write_text('\n'.join(observer_key_lines(d / 'observer.log')) + '\n')
        shutil.copyfile(d / 'observer.log', o / 'observer.log')          # raw guest-side observer output
        (o / 'raw').mkdir()
        logs = sorted(p for p in d.glob('*.log') if p.name not in ('console.log', 'observer.log'))
        for p in logs:                                                    # raw session records
            shutil.copyfile(p, o / 'raw' / p.name)
        lines = []
        for p in logs:
            lines.append('')
            lines.append('==== %s' % p.name)
            lines += transcript(p)
        (o / 'transcript.txt').write_text('\n'.join(lines) + '\n')
        print(st, 'transcript lines', len(lines))

    # offline confirmation of the hashes captured in the live guest
    rows = []

    def first_hash(path):
        for ln in transcript(path):
            if 'root:$1$' in ln:
                return ln.split('root:', 1)[1].split(':')[0]     # hash field only
        return None

    mac = run / 'mac'
    cases = [('mac/1_login_hardcoded.log (after boot)', first_hash(mac / '1_login_hardcoded.log'), PW),
             ('mac/3_admin_change_and_reboot.log (after admin chpasswd)',
              first_hash(mac / '3a_login_admin_pw.log'), ADMIN_PW),
             ('mac/3d_login_hardcoded_after_reboot.log (after reboot)',
              first_hash(mac / '3d_login_hardcoded_after_reboot.log'), PW),
             ('nomac/1_no_login_shell.log (invalid-MAC boot)',
              first_hash(run / 'nomac/1_no_login_shell.log'), PW)]
    rows.append('offline check: python3 crypt.crypt(<password>, <hash captured in the guest>) == <hash>')
    rows.append('firmware zip sha256 ' + sha)
    for title, h, pw in cases:
        ok = h is not None and crypt.crypt(pw, h) == h
        rows.append('%-62s %s  password=%r' % (title, 'MATCH   ' if ok else 'NO MATCH', pw))
        rows.append('%-62s hash %s' % ('', h))
    for title, h, pw in cases[:1]:
        other = crypt.crypt(ADMIN_PW, h) == h
        rows.append('control: same hash vs the admin password -> %s' % ('MATCH (unexpected)' if other else 'no match (as expected)'))
    (ev / 'hash_check.txt').write_text('\n'.join(rows) + '\n')
    print('\n'.join(rows))


if __name__ == '__main__':
    main()
