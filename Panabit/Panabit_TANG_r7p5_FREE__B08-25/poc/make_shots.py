#!/usr/bin/env python3
"""Render the B08-25 report screenshots with tools/shot/shot.py.

usage: make_shots.py <extracted vendor package dir> <poc/emu/evidence dir> <report_dir>

Code screenshots are sliced from the real vendor files by line number; emulation screenshots
render the captured evidence text files (lang "text").  Line width is kept <= ~112 characters."""
import json
import subprocess
import sys
import textwrap
from pathlib import Path

pkg, ev, rd = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), Path(sys.argv[3]).resolve()
shot = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
img = rd / 'image'
img.mkdir(exist_ok=True)
specs = rd / '_work' / 'shots'
specs.mkdir(parents=True, exist_ok=True)


def code(path, start, end):
    lines = (pkg / path).read_bytes().decode('gbk', 'replace').split('\n')
    return '\n'.join(l.rstrip('\r') for l in lines[start - 1:end])


def render(name, lang, title, body, start_line=1, hl=()):
    out = img / name
    spec = {'output': str(out), 'lang': lang, 'start_line': start_line, 'title': title, 'code': body}
    if hl:
        spec['hl_lines'] = hl
    sp = specs / (name.replace('.png', '.json'))
    sp.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, str(shot), str(sp)], capture_output=True, text=True)
    line = [l for l in (r.stdout + r.stderr).splitlines() if 'WROTE' in l]
    print(name, r.returncode, line[-1] if line else (r.stdout + r.stderr)[-300:])
    for side in out.parent.glob(out.stem + '.*'):
        if side.suffix != '.png':
            side.unlink()


def evidence(*names, width=112):
    out = []
    for n in names:
        for l in (ev / n).read_bytes().decode('utf-8', 'replace').replace('\r', '').split('\n'):
            if l.startswith('$ ') or l.startswith('# '):
                out.append(l)
            else:
                out.extend(textwrap.wrap(l, width, subsequent_indent='      ', break_long_words=True,
                                         break_on_hyphens=False) or [''])
        out.append('')
    while out and out[-1] == '':
        out.pop()
    return '\n'.join(out)


def hl_of(text, *needles, limit=40):
    """absolute line numbers (1-based) of the lines containing any needle"""
    res = []
    for i, l in enumerate(text.split('\n'), 1):
        if any(n in l for n in needles):
            res.append(i)
    assert 0 < len(res) <= limit, (needles, res)
    return res


SNC = 'app/webui/bin/system_news_check'
UP = 'admin/cgi-bin/system/ajax_sys_upload'

# 1 - vulnerable code: the cloud client fetches a file and sources it
code1 = code(SNC, 133, 204)
render('1.png', 'sh', 'app/webui/bin/system_news_check:133-204  get_dpi_news() - `${CURL} -k` fetch, `. ${cloud_info}`',
       code1, 133, [[146, 146], [158, 158], [174, 179], [194, 199], [204, 204]])

# 2 - API constant and the `curl -k` client used for every cloud request of the script
code2 = code(SNC, 17, 26)
render('2.png', 'sh', 'app/webui/bin/system_news_check:17-26  API constant and CURL definition (`-k` = no certificate check)',
       code2, 17, [[17, 17], [23, 23]])

# 3 - upload CGI: the only "verification" is existence checks + sourcing the package manifest
code3 = code(UP, 148, 198)
render('3.png', 'sh', 'admin/cgi-bin/system/ajax_sys_upload:148-198  upload_syspkt() - existence checks, then `. ${panabitinf}`',
       code3, 148, [[149, 149], [163, 163], [181, 181], [190, 190]])

if len(sys.argv) > 4 and sys.argv[4] == 'static':
    sys.exit(0)

# 4 - emulation: baseline of the installed vendor system, TLS control, attacker server log
t4 = evidence('run1_ttyS2_control.txt')
render('4_emulation.png', 'text',
       'Emulation 1/3 - installed vendor system in QEMU: no cloud-check config by default, `curl -k` control, attacker log',
       t4, 1, hl_of(t4, 'none running', 'exit=60', 'exit=0', 'self-signed cert accepted', '(not running)'))

# 5 - emulation: the vendor daemon's own cycle executes the sourced cloud file and installs the package
t5 = evidence('run1_daemon.txt')
render('5_emulation.png', 'text',
       'Emulation 2/3 - vendor daemon system_news_check, auto-upgrade OFF, vs. attacker cloud (self-signed cert)',
       t5, 1, hl_of(t5, 'upgrade=0', 'sourced-cloud-info RCE', 'have_new=1', 'dpi_check_stat=0', '6ce83c84',
                     'B08-25 POC MARKER', 'download_package'))

# 6 - emulation: web upload of an unsigned system package (factory default login)
t6 = evidence('run1_web.txt')
render('6_emulation.png', 'text',
       'Emulation 3/3 - web UI over HTTPS: admin/panabit -> upload_syspkt -> upgrade_sys_yes (unsigned package)',
       t6, 1, hl_of(t6, '"code": 1', 'Auth_OK', 'uploaded-panabit.inf RCE', 'uid=0(root)', '"code": 0',
                     'attacker panaos wrapper executed', 'sys_up_success'))
