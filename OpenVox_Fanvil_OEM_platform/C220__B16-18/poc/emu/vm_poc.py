"""B16-18 full-system PoC driver (QEMU ARM virt, Debian armmp kernel, vendor userspace unmodified).

Boots the vendor firmware to its web server XGUI (TCP 80), logs in to the vendor web UI the way
logon.htm does (factory default admin/admin), fetches /upgrade.htm and uploads the PoC packages
through the vendor upgrade form (multipart part "System") exactly as a browser would.  Every HTTP
response and the slice of the serial console produced while XGUI/libota handled the upload is
written under --out.

usage: python3 -I vm_poc.py --cpio <extended.cpio.gz> --img <dir with t1/t2/t3 .z> --out <dir>
                      [--user admin --password admin] [--order t2,t3,t1]

Host ports are bound to 127.0.0.1 only (slirp restrict=on); nothing but the loopback address is
contacted.  The VM is terminated in a finally block.
"""
import hashlib, json, os, re, shlex, signal, socket, subprocess as sp, sys, threading, time
from pathlib import Path

ap = sys.argv[1:]
def opt(name, default=None):
    return ap[ap.index(name) + 1] if name in ap else default
cpio = Path(opt('--cpio')).resolve()
img = Path(opt('--img')).resolve()
out = Path(opt('--out')).resolve(); out.mkdir(parents=True, exist_ok=True)
user, password = opt('--user', 'admin'), opt('--password', 'admin')
order = opt('--order', 't2,t3,t1').split(',')
kernel = Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
GUEST_IP = '192.168.1.179'
TAG = 'B16-18-poc'
FILES = {'t1': 't1_vendor.z', 't2': 't2_tampered_stale_crc.z', 't3': 't3_tampered_restamped.z'}

with socket.socket() as s:
    s.bind(('127.0.0.1', 0)); port = s.getsockname()[1]
net = ('user,id=lan,restrict=on,net=192.168.1.0/24,host=192.168.1.2,dhcpstart=%s,'
       'hostfwd=tcp:127.0.0.1:%d-%s:80' % (GUEST_IP, port, GUEST_IP))
cmd = ['qemu-system-arm', '-name', TAG, '-M', 'virt,highmem=off', '-cpu', 'cortex-a15', '-m', '512M',
       '-accel', 'tcg', '-nodefaults', '-display', 'none', '-monitor', 'none', '-no-reboot',
       '-serial', 'stdio', '-kernel', str(kernel), '-initrd', str(cpio),
       '-append', 'console=ttyAMA0,115200 rdinit=/lab-init panic=2 loglevel=7',
       '-netdev', net, '-device', 'virtio-net-device,netdev=lan', '-device', 'virtio-rng-device']
(out / 'argv.txt').write_text(shlex.join(cmd) + '\n')
summary = {'tag': TAG, 'host_port': port, 'qemu': shlex.join(cmd), 'steps': []}
def say(*a): print(*a, flush=True)
def interrupted(*_): raise InterruptedError()
signal.signal(signal.SIGHUP, interrupted); signal.signal(signal.SIGTERM, interrupted)

class Serial:
    def __init__(self, proc, logfile):
        self.proc, self.buf, self.lock = proc, b'', threading.Lock()
        self.log = open(logfile, 'wb', buffering=0)
        def reader():
            while True:
                b = proc.stdout.read1(65536)
                if not b: return
                with self.lock:
                    self.buf += b; self.log.write(b)
        threading.Thread(target=reader, daemon=True).start()
    def data(self, start=0):
        with self.lock: return self.buf[start:]
    def send(self, s):
        self.proc.stdin.write((s + '\n').encode()); self.proc.stdin.flush()
ser = None

def guest(cmds, label, wait=30):
    """Run shell commands on the vendor serial console (inittab: ::respawn:-/bin/sh)."""
    start = len(ser.data()); time.sleep(0.5)
    b, e = 'BEGIN_%s' % label, 'END_%s' % label
    ser.send('echo %s; %s; echo %s' % (b, '; '.join(cmds), e))
    until = time.monotonic() + wait
    while time.monotonic() < until and ser.proc.poll() is None:
        d = ser.data(start)
        if e.encode() + b'\r' in d.replace(b'\r\r\n', b'\n') and d.count(e.encode()) >= 2: break
        time.sleep(0.5)
    time.sleep(1.0)
    data = ser.data(start)
    (out / ('guest_%s.txt' % label)).write_bytes(data)
    txt = data.replace(b'\r\r\n', b'\n').replace(b'\r\n', b'\n').decode('latin1')
    m = re.search(re.escape(b) + r'\n(.*?)\n' + re.escape(e) + r'\n', txt, re.S)
    return (m.group(1) if m else txt)

def raw_http(method, path, body=b'', headers=(), timeout=300, name=None, version='HTTP/1.0'):
    req = ('%s %s %s\r\nHost: %s\r\nConnection: close\r\n' % (method, path, version, GUEST_IP)).encode()
    for k, v in headers: req += ('%s: %s\r\n' % (k, v)).encode()
    req += b'\r\n'
    cstart = len(ser.data())
    chunks, err = [], None
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=30); s.settimeout(timeout)
        t0 = time.monotonic()
        s.sendall(req + body)
        while True:
            b = s.recv(65536)
            if not b: break
            chunks.append(b)
        dt = time.monotonic() - t0
    except (socket.timeout, ConnectionResetError, BrokenPipeError, OSError) as e:
        err = repr(e); chunks.append(('\n[client: %s]\n' % err).encode()); dt = -1
    try: s.close()
    except Exception: pass
    data = b''.join(chunks)
    head, _, resp = data.partition(b'\r\n\r\n')
    time.sleep(4)                                   # let the guest finish logging about this request
    if name:
        (out / (name + '.response.bin')).write_bytes(data)
        (out / (name + '.console.txt')).write_bytes(ser.data(cstart))
        (out / (name + '.request.txt')).write_text(req.decode('latin1') + '[body %d bytes]\n' % len(body))
    status = head.split(b'\r\n')[0].decode('latin1')[:120]
    return dict(status=status, body_bytes=len(resp), seconds=round(dt, 2), head=head.decode('latin1'), body=resp, client_error=err)

def step(d):
    summary['steps'].append(d)
    say({k: v for k, v in d.items() if k not in ('head', 'body', 'body_preview')})
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')

def multipart(path, field='System'):
    bnd = '----B16PoCBoundary7f3a9c'
    head = ('--%s\r\nContent-Disposition: form-data; name="%s"; filename="firmware.z"\r\n'
            'Content-Type: application/octet-stream\r\n\r\n' % (bnd, field)).encode()
    return bnd.encode(), head + path.read_bytes() + ('\r\n--%s--\r\n' % bnd).encode()

proc = sp.Popen(cmd, stdin=sp.PIPE, stdout=sp.PIPE, stderr=sp.DEVNULL)
code = 0
try:
    summary['qemu_pid'] = proc.pid
    ser = Serial(proc, out / 'console.log')
    say('vm pid', proc.pid, 'host port', port)
    t0 = time.monotonic()
    up = None
    while time.monotonic() - t0 < 150 and proc.poll() is None:
        try:
            r = raw_http('GET', '/', timeout=20)
            if r['status'].startswith('HTTP/1.'):
                up = r; break
        except OSError:
            pass
        time.sleep(2)
    summary['web_up_s'] = round(time.monotonic() - t0, 1)
    if not up:
        say('vendor web server never answered'); code = 3
    else:
        say('vendor web server up after', summary['web_up_s'], 's:', up['status'])
        step(dict(name='01_get_root_no_cookie', request='GET /', **{k: up[k] for k in ('status', 'body_bytes', 'seconds', 'head', 'client_error')},
                  login_page=b'<title>Login</title>' in up['body']))
        jar = {}
        def absorb(head):
            for k, v in re.findall(r'Set-Cookie:\s*([^=;\s]+)=([^;\r\n]+)', head, re.I): jar[k] = v
        def jar_cookie():
            return ('Cookie', '; '.join('%s=%s' % kv for kv in jar.items())) if jar else None
        absorb(up['head'])
        cookie = None
        # logon.htm: new xAjax("GET", "key==nonce?now=<ms>") -> responseText = nonce; cookie auth=<nonce>
        now = int(time.time() * 1000)
        variants = [('/key==nonce?now=%d' % now, [], 'HTTP/1.0'),
                    ('/key==nonce?now=%d' % now, [('Referer', 'http://%s/' % GUEST_IP), ('Accept', '*/*')], 'HTTP/1.1'),
                    ('/key==nonce', [('Referer', 'http://%s/logon.htm' % GUEST_IP), ('Accept', '*/*')], 'HTTP/1.1'),
                    ('/key==nonce', [], 'HTTP/1.0')]
        n, nonce = None, ''
        for vi, (vpath, vhdrs, vver) in enumerate(variants):
            n = raw_http('GET', vpath, headers=[h for h in [jar_cookie()] if h] + vhdrs, name='02_get_nonce_v%d' % vi, version=vver)
            absorb(n['head'])
            nonce = n['body'].strip().decode('latin1', 'replace')
            step(dict(name='02_get_nonce_v%d' % vi, request='GET %s %s %s (cookie %s)' % (vpath, vhdrs, vver, jar),
                      **{k: n[k] for k in ('status', 'body_bytes', 'seconds', 'client_error')}, body_preview=nonce[:120]))
            if n['status'].endswith('200 OK'): break
        if n['status'].endswith('200 OK') and nonce and re.fullmatch(r'[0-9A-Za-z]+', nonce):
            jar['auth'] = nonce                       # document.cookie = "auth=" + nonce (getNonce)
            digest = hashlib.md5(('%s:%s:%s' % (user, password, nonce)).encode()).hexdigest()
            body = ('encoded=%s%%3A%s&CurLanguage=0&ReturnPage=%%2F' % (user, digest)).encode()
            l = raw_http('POST', '/', body, [('Content-Type', 'application/x-www-form-urlencoded'),
                                             ('Content-Length', str(len(body))), jar_cookie()], name='03_login')
            absorb(l['head'])
            step(dict(name='03_login', request='POST / encoded=%s:md5(%s:%s:<nonce>) (cookie %s)' % (user, user, '*' * len(password), jar),
                      **{k: l[k] for k in ('status', 'body_bytes', 'seconds', 'client_error')}))
            p = raw_http('GET', '/upgrade.htm', headers=[jar_cookie()], name='04_get_upgrade_page')
            absorb(p['head'])
            logged_in = b'FORM_SOFTWARE' in p['body']
            step(dict(name='04_get_upgrade_page', request='GET /upgrade.htm (cookie %s)' % jar,
                      **{k: p[k] for k in ('status', 'body_bytes', 'seconds', 'client_error')},
                      has_upgrade_form=logged_in, still_login_page=b'<title>Login</title>' in p['body']))
            cookie = jar_cookie() if logged_in else None
        else:
            say('login failed: nonce step did not succeed')
        if cookie and '--cgi' in ap:
            # Recovery-mode entry point run by hand on the vendor console: the same vendor library
            # (webroot/cgi-bin/ota-upgrade-cgi -> ota_file_upgrade_from_fp), multipart body on stdin.
            for tag in order:
                image = img / FILES[tag]
                start = len(ser.data()); t1 = time.monotonic()
                ser.send('sh /lab/cgi_run.sh /lab/img/%s %s' % (FILES[tag], tag))
                marker = 'CGI_%s done' % tag
                while time.monotonic() - t1 < 240 and proc.poll() is None:
                    if marker.encode() in ser.data(start): break
                    time.sleep(1)
                time.sleep(2)
                data = ser.data(start)
                (out / ('cgi_%s.console.txt' % tag)).write_bytes(data)
                txt = data.replace(b'\r\r\n', b'\n').replace(b'\r\n', b'\n').decode('latin1')
                m = re.search(r'CGI_%s_rc=(-?\d+) response_bytes=(\d+)' % tag, txt)
                step(dict(name='06_cgi_%s' % tag, request='/webroot/cgi-bin/ota-upgrade-cgi < multipart(%s) (lab/cgi_run.sh)' % FILES[tag],
                          seconds=round(time.monotonic() - t1, 1), exit_status=m.group(1) if m else '?', response_bytes=m.group(2) if m else '?'))
        if cookie and '--skip-http' not in ap:
            for tag in order:
                image = img / FILES[tag]
                bnd, body = multipart(image)
                hdrs = [('Content-Type', 'multipart/form-data; boundary=' + bnd.decode()), ('Content-Length', str(len(body))), cookie]
                name = '05_upload_%s' % tag
                r = raw_http('POST', '/upgrade.htm', body, hdrs, name=name)
                absorb(r['head'])
                step(dict(name=name, request='POST /upgrade.htm multipart part "System" = %s (%d bytes, sha256 %s)' % (
                          FILES[tag], image.stat().st_size, hashlib.sha256(image.read_bytes()).hexdigest()),
                          **{k: r[k] for k in ('status', 'body_bytes', 'seconds', 'client_error')},
                          body_preview=r['body'][:400].decode('latin1', 'replace')))
                if proc.poll() is not None:
                    say('QEMU exited after', tag, 'rc =', proc.returncode); break
                time.sleep(6)
            if proc.poll() is None:
                txt = guest(['ls -la /tmp', 'echo ---; cat /tmp/partition_burning.sh 2>&1', 'echo ---; ls -l /tmp/kernel /tmp/customer /tmp/app /tmp/LOGO /tmp/ota_download_success 2>&1',
                             'echo ---; ps | grep -v grep | grep -E "XGUI|ota|system_burning|system_upgrade"'], 'after', wait=40)
                (out / 'guest_after.txt').write_text(txt)
                say('guest after:', txt.strip()[:900])
        else:
            code = 4
except InterruptedError:
    code = 9
except Exception as e:  # keep going to the cleanup, record the failure
    code = 8; summary['error'] = repr(e); say('ERROR', repr(e))
finally:
    if proc.poll() is None:
        time.sleep(2)
        proc.terminate()
        try: proc.wait(timeout=10)
        except sp.TimeoutExpired: proc.kill(); proc.wait()
    summary['qemu_exit'] = proc.returncode
    (out / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    say('QEMU exit', proc.returncode)
sys.exit(code)
