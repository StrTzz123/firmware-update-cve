#!/usr/bin/env python3
"""Render the B06-16 report screenshots with tools/shot/shot.py from real firmware / capture files.
usage: make_shots.py static <rootfs> <listing.txt> <image_dir>
       make_shots.py emulation <l1_dir> <l2_log> <image_dir>
Every code / transcript line shown comes from the named file; the L1 transcript is a condensation of the
raw capture (secrets and session tokens masked, long lines wrapped, indentation added)."""
import json, re, subprocess, sys, textwrap, urllib.parse
from pathlib import Path

shot = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
EV = 'emulation_evidence/poc/'


def render(name, lang, title, code, start_line=1, hl=None):
    out = Path(sys.argv[-1]) / name
    spec = {'output': str(out.resolve()), 'lang': lang, 'start_line': start_line, 'title': title, 'code': code}
    if hl:
        spec['hl_lines'] = hl
    sp = out.with_suffix('.spec.json')
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, shot, str(sp)], capture_output=True, text=True)
    print(name, 'rc=%d' % r.returncode, (r.stdout + r.stderr).strip().splitlines()[-1][:160])
    sp.unlink()
    html = out.with_suffix('.png.html')
    if html.exists():
        html.unlink()


def excerpt(path, first, last):
    lines = Path(path).read_text(encoding='utf-8', errors='replace').split('\n')
    return '\n'.join(lines[first - 1:last])


def wrap(line, width, indent=''):
    return textwrap.wrap(line, width, initial_indent=indent, subsequent_indent=indent,
                         break_long_words=True, break_on_hyphens=False) or [indent]


mode = sys.argv[1]
if mode == 'static':
    rootfs, listing = Path(sys.argv[2]), Path(sys.argv[3])
    lua = rootfs / 'usr/lib/lua/luci/controller/admin/administrate.lua'
    render('1.png', 'lua',
           '/usr/lib/lua/luci/controller/admin/administrate.lua:383-398  action_ftp_upgrade()',
           excerpt(lua, 383, 398), 383, [[392, 393], 396])
    render('2.png', 'bash',
           '/lib/upgrade/platform.sh:1-19  image gate and flash path used by /sbin/sysupgrade',
           excerpt(rootfs / 'lib/upgrade/platform.sh', 1, 19), 1, [[10, 11], [15, 16]])
    text = Path(listing).read_text().rstrip('\n').split('\n')
    start = 4  # skip the 3 comment lines of the listing
    body = text[start - 1:]
    want = ('004006dc', '00400724', '0040072c', '0040073c', '00400744')
    hl = [start + i for i, l in enumerate(body) if l[:8] in want]
    render('3.png', 'text',
           '/usr/sbin/verify_image  main() @ 0x400670  (MIPS32 LE) - capstone listing with analyst comments',
           '\n'.join(body), start, hl)
elif mode == 'emulation':
    l1, l2 = Path(sys.argv[2]), Path(sys.argv[3])
    http = (l1 / 'poc_http.txt').read_text(encoding='utf-8', errors='replace')
    vm = [l.split('+08:00 ', 1)[1] if '+08:00 ' in l else l for l in (l1 / 'vm.log').read_text().split('\n')]
    obs = re.sub(r'\x1b\[[0-9;]*m', '', (l1 / 'observer.log').read_text(encoding='utf-8', errors='replace'))
    res = json.loads((l1 / 'result.json').read_text())
    blocks, cur = {}, None
    for line in http.split('\n'):
        if line.startswith('##### ['):
            cur = line[7:].split(']')[0]
            blocks[cur] = [line]
        elif cur:
            blocks[cur].append(line)

    def g(name, needle):
        return [l for l in blocks[name] if needle in l]

    def status(name):
        return g(name, '< HTTP')[0].split('< HTTP/1.1 ', 1)[1]

    def body(name):
        b = blocks[name]
        return b[b.index('< [body]') + 1:]

    L = ['[L1] full-system QEMU 10.2.1: qemu-system-mipsel -M malta -cpu 24Kf -m 256 -accel tcg, one VM',
         '     kernel vmlinux-4.19.0-21-4kc-malta, vendor TG463 rootfs (SquashFS at 0x200000) packed byte for byte as',
         '     vendor /sbin/init (procd) and uhttpd started by the firmware\'s own init scripts',
         '     -nic user,model=pcnet,restrict=on,hostfwd=tcp:127.0.0.1:%d-192.168.1.1:80 ; VM stopped with SIGTERM' % res['host_port'],
         '     raw captures: %srun_l1_fullsystem/{vm.log,poc_http.txt,observer.log,console.log}' % EV, '',
         '--- host driver log (%srun_l1_fullsystem/vm.log) ---' % EV]
    for l in vm:
        if any(k in l for k in ('HTTP 80 reachable', '1-unauth-post', '2-unauth-marker', '3-login', '4-auth-page',
                                '5-inject-p1', '6-marker', '7-inject-p2', '8-gate', 'reaped', 'left for')):
            L.append(l)
    L += ['', '--- HTTP exchange, condensed from %srun_l1_fullsystem/poc_http.txt ---' % EV]
    L += ['[1] negative control: the injection POST sent WITHOUT a session cookie',
          '    POST /cgi-bin/luci/admin/administrate/ftp_upgrade   (same form fields as in [5])',
          '    -> %s' % status('1-unauth-post'),
          '       page body is the login form: %s' % g('1-unauth-post', 'Authorization Required')[0].strip(),
          '[2] GET /b0616_poc.txt   -> %s   (nothing was executed)' % status('2-unauth-marker'),
          '[3] login: POST /cgi-bin/luci   ' + g('3-login', '> [body]')[0].split('> [body] ')[1]]
    cookie = g('3-login', '< Set-Cookie')[0].split('Set-Cookie: ', 1)[1]
    L.append('    <- Set-Cookie: ' + re.sub(r'[a-f0-9]{32}', lambda m: '<%d-hex>' % len(m.group(0)), cookie))
    L += ['[4] GET /cgi-bin/luci/;stok=<token>/admin/administrate/ftp_upgrade   (session cookie)',
          '    -> %s' % status('4-auth-page')]
    for l in g('4-auth-page', 'name="ftp_flash"') + g('4-auth-page', 'name="ftp_path"'):
        L.append('       ' + l.strip())
    kv = dict(p.split('=', 1) for p in g('5-inject-p1', '> [body]')[0].split('> [body] ')[1].split('&'))
    L += ['[5] POST /cgi-bin/luci/;stok=<token>/admin/administrate/ftp_upgrade   (session cookie)',
          '    form fields: ' + ' '.join('%s=%s' % (k, urllib.parse.unquote_plus(v)) for k, v in kv.items() if k != 'ftp_path'),
          '    ftp_path (URL-decoded) =']
    L += wrap(urllib.parse.unquote_plus(kv['ftp_path']), 92, '      ')
    L += ['    -> %s' % status('5-inject-p1'),
    ]
    L += wrap('page text: ' + g('5-inject-p1', 'does not contain a supported format')[0].strip().replace('\t', ''), 94, '       ')
    L += [
          '       (curl was cut off by the ";" and "#", so no image was downloaded and sysupgrade was not reached)',
          '[6] GET /b0616_poc.txt   -> %s   %s' % (status('6-marker'), g('6-marker', '< Content-Length')[0].split('< ', 1)[1])]
    for l in body('6-marker'):
        if l.strip():
            L += wrap(l, 98, '       ')
    kv2 = dict(p.split('=', 1) for p in g('7-inject-p2', '> [body]')[0].split('> [body] ')[1].split('&'))
    L += ['[7] second POST like [5] with a ftp_path that builds a forged image in the guest and runs the vendor gate:',
          '    ftp_path (URL-decoded) =']
    L += wrap(urllib.parse.unquote_plus(kv2['ftp_path']), 92, '      ')
    L += ['    -> %s' % status('7-inject-p2'),
          '[8] GET /b0616_gate.txt  -> %s   %s' % (status('8-gate'), g('8-gate', '< Content-Length')[0].split('< ', 1)[1])]
    for l in body('8-gate'):
        if l.strip():
            L += wrap(l, 98, '       ')
    L += ['', '--- guest observer on ttyS1 (%srun_l1_fullsystem/observer.log, last snapshot) ---' % EV]
    snap = obs.split('=== POC MARKERS ===')[-1].split('=== END POC MARKERS ===')[0].strip('\n').split('\n')
    for l in snap:  # the output of the observer's "ls -l <marker files>" line
        if l.startswith('-rw-r') or l.startswith('ls:'):
            L.append(re.sub(r'\s+', ' ', l))
        else:
            break
    text = '\n'.join(L)
    (l1 / 'l1_transcript.txt').write_text(text + '\n')
    keys = ('uid=0(admin)', '[2] GET', '[5] POST', '[6] GET', 'platform_check_image(forged) rc=0', '[1] negative')
    hl = [i for i, l in enumerate(text.split('\n'), 1) if any(k in l for k in keys)]
    render('4_emulation.png', 'text',
           'Full-system QEMU (mipsel): LuCI FTP Upgrade command injection - real driver log and HTTP capture',
           text, 1, hl)
    l2t = l2.read_text().strip('\n').split('\n')
    hl2 = [i for i, l in enumerate(l2t, 1) if 'exit code' in l]
    render('5_emulation.png', 'text',
           'qemu-user (qemu-mipsel): unmodified vendor verify_image on the real and on forged images',
           '\n'.join(l2t), 1, hl2)
    print(text)
