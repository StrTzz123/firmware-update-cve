#!/usr/bin/env python3
"""Render the full-system run (<out dir> of vm_poc.py) into a plain-text transcript.

usage: make_transcript.py <out dir> <console_cmds.txt>
Only re-arranges captured bytes: raw HTTP responses (*.http), result.json and the serial console log.
"""
import json, pathlib, re, sys

out = pathlib.Path(sys.argv[1])
res = json.loads((out / 'result.json').read_text())
console = (out / 'console.log').read_bytes().decode('latin1').replace('\r', '')
lines = console.split('\n')
w = lambda s: print(s[:116])  # noqa: E731  (keep lines narrow enough for the screenshot)

w('# Fanvil X7 B10-17 - full-system QEMU, vendor rootfs + vendor rcS, recovery (POST) branch')
argv = [a.replace(str(pathlib.Path.home()), '~').replace(str(out), '<out>') for a in res['qemu']]
argv[argv.index('-initrd') + 1] = 'post.cpio'          # vendor rootfs + lab overlay (run_fullsystem.sh)
i = argv.index('-netdev') + 1                               # long option value: one piece per line
argv[i:i + 1] = [p + ',' for p in argv[i].split(',')[:-1]] + [argv[i].split(',')[-1]]
row = []
for a in argv:                                        # wrap the recorded command line
    if len(' '.join(row + [a])) > 108 and row:
        w(('#   ' + ' '.join(row)) if len(row) else '#   ' + row)
        row = []
    row.append(a)
w('#   ' + ' '.join(row))
w('# guest 192.168.1.179:8080 forwarded to 127.0.0.1:%d ; httpd answered after %.1f s ; total %.1f s' % (
    res['host_port'], res['http_ready_after_s'], res['elapsed_s']))
w('')
w('## guest serial console: vendor boot flow (S034lab-post stands in for the 3 s key press of S009udev)')
for ln in lines:
    s = ln.strip()
    if s.startswith('=== LAB netstat ==='):
        break
    ps_row = re.match(r'\d+\s+root\s+\d+:\d+', s) or 'LISTEN' in s
    if s.startswith('LAB S034') or s.startswith('+ cat /var/run/postdetect') \
            or s.startswith('+ [ -f /usr/sbin/httpd ]') or ('httpd -h /webroot' in s and not ps_row):
        w(s[:116])
w('')
w('## commands typed on the guest console (ttyAMA0) after the requests')
lab = False
for ln in lines:
    s = ln.strip()
    if s.startswith('=== LAB netstat ==='):
        lab = True
    if lab and (s.startswith('=== LABDONE') or s.startswith('=== LAB SAMPLE')):
        break
    if lab and (s.startswith('=== LAB') or s.startswith('192.168.1.179 #') or 'LISTEN' in s
                or 'httpd -h /webroot' in s or s.startswith('/html:') or s.startswith('*.php')
                or s.startswith('console=') or s == '1'):
        if 'echo' in s or 'portmap' in s or 'LAB SAMPLE' in s:
            continue
        w(re.sub(r'^\d+\.\d+\.\d+\.\d+ # ', '', s)[:110])
w('')
w('## requests sent from the host to 127.0.0.1:%d - never any Authorization header, cookie or session' % res['host_port'])
bodies = {'control_401': None, 'cgi_status': None, 'post_garbage': "multipart: 300 x 'A'",
          'post_otherpid': 'multipart: vendor image, ASCII product id changed 6926 -> 6927',
          'post_vendor': 'multipart: vendor x7-6926-P0.18.21-2.0.5-3845T2020-05-09-20.38.45.z',
          'post_forged': 'multipart: forged.z = vendor + 22-byte marker in the rootfs payload, CRC-32 restamped',
          'post_forged_inner': 'multipart: forged_inner.bin = forged.z without its 0x60-byte wrapper'}
for p in res['probes']:
    raw = (out / ('%d_%s.http' % (p['n'], p['name']))).read_bytes().decode('latin1').replace('\r', '')
    head, _, body = raw.partition('\n\n')
    status = head.split('\n')[0]
    auth = [h for h in head.split('\n')[1:] if h.lower().startswith('www-authenticate')]
    q = p['path'].replace('/cgi-bin/ota-upgrade-cgi', '<CGI>')
    w('[%d] %s %s' % (p['n'], p['method'], q))
    if bodies.get(p['name']):
        w('    body: %s' % bodies[p['name']])
    w('    <- %s%s  (%d bytes, %.1f s)' % (status, ' ; ' + auth[0] if auth else '', p['body_bytes'], p['seconds']))
    b = ' '.join(body.replace('<html><title>Linux OTA upgrade</title><body>', '').replace('<br>', ' | ').split())
    w('       %s' % b[:108])
w('')
w('## what the CGI itself logged to /dev/console during those requests (fopen("/dev/console","w"))')
for ln in lines:
    s = ln.strip()
    i = s.find('OTA ')
    if i < 0:
        continue
    s = s[i:]
    if s.startswith('OTA started (SERVER_SOFTWARE'):
        continue
    w(s[:110])
