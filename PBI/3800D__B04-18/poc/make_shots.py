#!/usr/bin/env python3
"""Render the five screenshots of the B04-18 report with tools/shot/shot.py.

Every character shown comes from the verbatim evidence files in poc/evidence/ (vendor files copied
from the firmware and the raw emulation outputs); nothing is typed by hand. Header lines that
name a file / line range / request are the only added text and are marked with "[" / "# =====".

Usage: make_shots.py <report_dir>      (needs the pygments + node environment of shot.py)
"""
import json, pathlib, subprocess, sys

RD = pathlib.Path(sys.argv[1]).resolve()
EV, IMG = RD / 'poc' / 'evidence', RD / 'image'
SPEC = EV / 'shots'
SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
SPEC.mkdir(parents=True, exist_ok=True)
IMG.mkdir(exist_ok=True)


def render(name, title, lines, lang, start_line, hl):
    code = '\n'.join(lines)
    wide = max(len(l) for l in lines)
    for l in lines:
        if len(l) > 118: print('   LONG', len(l), l)
    assert wide <= 122, (name, wide)   # raw log line of the jail header is 122 chars
    spec = dict(output=str(IMG / name), lang=lang, start_line=start_line, hl_lines=hl, title=title, code=code)
    sp = SPEC / name.replace('.png', '.json')
    sp.write_text(json.dumps(spec, indent=1, ensure_ascii=False) + '\n')
    r = subprocess.run([sys.executable, SHOT, str(sp)], capture_output=True, text=True)
    print('%-18s rc=%d %4d lines, max %3d chars %s' % (name, r.returncode, len(lines), wide, (r.stderr or r.stdout).strip()[-120:]))
    return r.returncode


def read(p):
    return (EV / p).read_text(encoding='latin1').split('\n')


# ---------------------------------------------------------------- 1. upgrade.cgi (SH-4 disassembly)
dis = read('static/upgrade.cgi.uploadFile.dis')
seg = dis[274:339]                      # listing lines 275-339 == addresses 0x4016f4 .. 0x401774
render('1.png', 'target.tgz!target/web/apache/cgi-bin/upgrade.cgi  uploadFile() @0x4014d0: strtok(name, "\\\\") strips only backslashes, '
       'then sprintf(path, "/var/ftp/pub/%s", name)  [capstone SH4 listing; listing line N, address in column 1]',
       seg, 'text', 275, [[275, 281], [330, 339]])

# ---------------------------------------------------------------- 2. vendor update scripts
up, fu = read('static/upgrade.sh'), read('static/forceupgrade.sh')


def section(label, src, a, b):
    body = [l.expandtabs(4).rstrip() for l in src[a - 1:b]]
    return [label] + body + ['']


lines, hl = [], []
for label, src, a, b, mark in [
    ('# ===== 3800D.tgz!target/upgrade:27-44  chip-type gate; the checker "versionc" is shipped by the package itself =====',
     up, 27, 44, [(30, 31), (37, 37)]),
    ('# ===== 3800D.tgz!target/upgrade:54-66  a package-shipped updater replaces /bin/upgrade and is run as root =====',
     up, 54, 66, [(54, 66)]),
    ('# ===== 3800D.tgz!target/upgrade:92-99  kernel written to flash: no signature, hash or model check =====',
     up, 92, 99, [(97, 98)]),
    ('# ===== target.tgz!target/main/forceupgrade:8-24  web upload / FTP / USB path, package = /var/ftp/pub/target.tgz =====',
     fu, 8, 24, [(13, 24)]),
]:
    lines.append(label)
    base = len(lines) + 1                # display line number of script line a
    lines += [l.expandtabs(4).rstrip() for l in src[a - 1:b]] + ['']
    for lo, hi in mark:
        hl.append([base + lo - a, base + hi - a])
while lines and lines[-1] == '':
    lines.pop()
render('2.png', 'vendor update scripts (verbatim, tabs shown as 4 spaces): package-supplied updaters and unchecked flash write',
       lines, 'bash', 1, hl)

# ---------------------------------------------------------------- 3. httpd.conf
hc = read('static/httpd.conf')
lines, hl = [], []
for label, a, b, mark in [
    ('# ===== conf/httpd.conf:250-251  CGIs run as nobody, not root =====', 250, 251, [(250, 251)]),
    ('# ===== conf/httpd.conf:284 =====', 284, 284, []),
    ('# ===== conf/httpd.conf:392-396  only names starting with ".ht" are denied -> /.passwd is served =====', 392, 396, [(392, 392)]),
    ('# ===== conf/httpd.conf:583 and 590-595 =====', 583, 583, []),
    (None, 590, 595, []),
    ('# ===== conf/httpd.conf:956-961  Basic auth for every CGI; the user file is the downloadable .passwd =====', 956, 961, [(956, 961)]),
    ('# ===== conf/httpd.conf:962-967  OEM CGIs, .oem-passwd =====', 962, 967, []),
]:
    if label:
        lines.append(label)
    base = len(lines) + 1                # display line number of first config line
    lines += [l.expandtabs(4).rstrip() for l in hc[a - 1:b]] + ['']
    for lo, hi in mark:
        hl.append([base + lo - a, base + hi - a])
while lines and lines[-1] == '':
    lines.pop()
render('3.png', 'target.tgz!target/web/apache/conf/httpd.conf (Apache 1.3.39): Basic auth on /cgi-bin/ and the user file under DocumentRoot',
       lines, 'apacheconf', 1, hl)

# ---------------------------------------------------------------- 4. Level 1 (full-system QEMU)
res = json.loads((EV / 'level1' / 'result.json').read_text())
port = res['host_port']
L = []         # (text, highlight?)


def hdr(t, h=False):
    L.append((t, h))


def raw(name, keep, body=True):
    data = (EV / 'level1' / name).read_bytes().decode('latin1')
    head, sep, bd = data.partition('\r\n\r\n')
    for l in head.split('\r\n'):
        if l.startswith(keep):
            L.append((l, l.startswith('HTTP/1.1') or l.startswith('WWW-Authenticate')))
    if body and sep:
        L.append(('', False))
        for l in bd.split('\r\n'):
            l = l.rstrip('\n')                # raw bodies end with a bare LF; keep one line per list entry
            if l:
                L.append((l, l.startswith('B04-18-PoC') or l.startswith('root:')))


hdr('[Level 1  qemu-system-sh4 -M r2d (TCG), TuxBoot SH4 zImage 5.15 + initramfs; vendor Apache/1.3.39 from target.tgz')
hdr('[  unmodified (sha256 in guest = firmware); rcS layout: tmpfs /var, /var/ftp/pub 777, Apache tree owned nobody:nobody]')
hdr('[  httpd children run as nobody; responses below are the raw files, Date/ETag headers left out of the picture]')
hdr('[  guest 10.10.70.48:80 -> host 127.0.0.1:%d]' % port)
hdr('')
hdr('[01] GET /.passwd, no credentials                       01_get_passwd_noauth.raw')
raw('01_get_passwd_noauth.raw', ('HTTP/1.1', 'Server:', 'Content-Length', 'Content-Type'))
hdr('')
hdr('[03] POST /cgi-bin/upgrade.cgi, no credentials            03_post_traversal_noauth.raw')
hdr('     multipart filename="../../../usr/local/apache/htdocs/poc_b04_18_noauth.html"')
raw('03_post_traversal_noauth.raw', ('HTTP/1.1', 'Server:', 'WWW-Authenticate', 'Content-Type'), body=False)
hdr('')
hdr('[06] same POST with  Authorization: Basic base64(root:12345)   06_post_traversal_auth.raw')
raw('06_post_traversal_auth.raw', ('HTTP/1.1', 'Server:', 'Content-Type'), body=False)
hdr('')
hdr('[07] GET /poc_b04_18.html, no credentials                07_get_written_file.raw')
raw('07_get_written_file.raw', ('HTTP/1.1', 'Server:', 'Content-Length', 'Content-Type'))
hdr('')
hdr('[guest serial console after the requests            poc/evidence/level1/fs-evidence.txt]')
fs = read('level1/fs-evidence.txt')
take = {6, 7, 8, 9, 10, 11, 20, 21, 22, 25, 26, 27}
for i, l in enumerate(fs, 1):
    if i in take:
        L.append((l, i in (6, 8, 11, 21, 26, 27)))
lines = [t for t, _ in L]
hl = [[i, i] for i, (_, h) in enumerate(L, 1) if h]
render('4_emulation.png', 'Level 1, full-system QEMU: /.passwd without login, upgrade.cgi behind Basic auth, traversal write as nobody '
       '(real captured output)', lines, 'text', 1, hl)

# ---------------------------------------------------------------- 5. Level 2 (qemu-sh4 user mode)
l2 = read('level2/l2_unsigned_update.log')
L = [
    ('[Level 2  qemu-sh4 user mode: the unmodified vendor script /bin/forceupgrade', False),
    ('[          (sha256 2ccce83e...b358b = target.tgz!target/main/forceupgrade, line 1 "#!/bin/sh")', False),
    ('[  run as uid 0 inside a bwrap jail; Debian SH4 BusyBox stands in for the device BusyBox; attacker package = target.tgz]', False),
]
sel = list(range(1, 6)) + [12, 13] + list(range(16, 36))   # jail identity, vendor script hash, package, vendor run, result
for i in sel:
    t = l2[i - 1]
    L.append((t, i in (16, 25, 26, 29, 31, 35)))
lines = [t for t, _ in L]
hl = [[i, i] for i, (_, h) in enumerate(L, 1) if h]
render('5_emulation.png', 'Level 2, qemu-sh4 user mode: vendor forceupgrade runs the script shipped inside an unsigned update package '
       '(real captured output)', lines, 'text', 1, hl)
