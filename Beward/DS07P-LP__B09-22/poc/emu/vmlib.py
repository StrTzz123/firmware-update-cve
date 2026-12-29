#!/usr/bin/env python3
"""QEMU / HTTP helpers for the B09-22 (Beward DS07P-LP 3.1.0.0.4.27) emulation PoC.

One qemu-system-arm VM per process.  Guest = unmodified vendor files + Debian armel runtime +
lab init (guest-init.sh), kernel vmlinuz-6.1.0-50-armmp on -M virt.  The guest is reachable only
through 127.0.0.1 (slirp restrict=on, the guest itself cannot reach anything outside):
  host 127.0.0.1:<port>   -> guest 10.0.2.15:80    (vendor ix3000 web server)
  host 127.0.0.1:<port2>  -> guest 10.0.2.15:2222  (lab operator shell: one /bin/sh per connection)
"""
import hashlib
import json
import pathlib
import re
import shlex
import socket
import subprocess
import time

KERNEL = pathlib.Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
GUEST_IP = '10.0.2.15'
BOUNDARY = '----B0922B0UNDARY'
VENDOR_START = '=== LAB: launching unmodified /usr/ix3000 ==='


def free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()
    return port


class Vm:
    def __init__(self, out, initrd):
        self.out = pathlib.Path(out)
        self.out.mkdir(parents=True, exist_ok=True)
        self.initrd = str(initrd)
        self.port, self.port2 = free_port(), free_port()
        self.console = self.out / 'console.log'
        self.args = ['qemu-system-arm', '-name', 'B09-22-' + re.sub(r'[^A-Za-z0-9_.-]', '_', self.out.name),
                     '-M', 'virt,highmem=off', '-cpu', 'cortex-a7', '-smp', '2', '-m', '512M', '-accel', 'tcg',
                     '-display', 'none', '-nodefaults', '-no-reboot', '-monitor', 'none',
                     '-kernel', str(KERNEL), '-initrd', self.initrd,
                     '-append', 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=4 panic=-1',
                     '-serial', 'file:%s' % self.console,
                     '-device', 'virtio-rng-device',
                     '-netdev', 'user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24,'
                               'hostfwd=tcp:127.0.0.1:%d-%s:80,hostfwd=tcp:127.0.0.1:%d-%s:2222'
                               % (self.port, GUEST_IP, self.port2, GUEST_IP),
                     '-device', 'virtio-net-device,netdev=lan,mac=52:54:00:09:22:01',
                     '-pidfile', str(self.out / 'vm.pid')]
        self.p = None
        self.start = None
        self.qlog = None

    def launch(self):
        self.qlog = (self.out / 'qemu.log').open('wb', buffering=0)
        self.qlog.write(('$ ' + shlex.join(self.args) + '\n').encode())
        self.p = subprocess.Popen(self.args, stdin=subprocess.DEVNULL, stdout=self.qlog, stderr=subprocess.STDOUT,
                                  start_new_session=True)
        self.start = time.monotonic()
        self.qlog.write(('pid=%d\n' % self.p.pid).encode())
        (self.out / 'vm.json').write_text(json.dumps({'pid': self.p.pid, 'http_port': self.port, 'shell_port': self.port2,
                                                      'start': time.time()}) + '\n')
        return self

    def alive(self):
        return self.p is not None and self.p.poll() is None

    def console_text(self):
        try:
            return self.console.read_bytes().decode('utf-8', 'replace').replace('\r', '')
        except FileNotFoundError:
            return ''

    def vendor_lines(self):
        """[(line number in console.log, line)] for everything the vendor program printed."""
        lines = self.console_text().split('\n')
        try:
            start = lines.index(VENDOR_START) + 1
        except ValueError:
            start = len(lines)
        return list(enumerate(lines[start:], start + 1))

    def wait_console(self, needle, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if needle in self.console_text():
                return time.monotonic() - self.start
            if not self.alive():
                return None
            time.sleep(0.5)
        return None

    def close(self):
        if self.p is not None:
            if self.alive():
                self.p.terminate()
                try:
                    self.p.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    self.p.kill()
                    self.p.wait()
            if self.qlog:
                self.qlog.write(('qemu rc=%s elapsed=%.2f\n' % (self.p.returncode, time.monotonic() - self.start)).encode())
                self.qlog.close()


class Guest:
    """Operator channel: every cmd() opens one TCP connection to the guest's `nc -ll -e /bin/sh`
    (guest port 2222) and runs the line in a fresh /bin/sh."""

    def __init__(self, vm):
        self.vm, self.n = vm, 0

    def cmd(self, line, timeout=60):
        self.n += 1
        tag = '===LAB:cmd#%d:rc=' % self.n
        try:
            s = socket.create_connection(('127.0.0.1', self.vm.port2), timeout=15)
        except OSError as e:
            return None, 'connect to the guest shell failed: %s\n' % e
        s.settimeout(timeout)
        s.sendall(('%s\necho "%s$?"\n' % (line, tag)).encode())
        buf = b''
        # the shell keeps running after the tag: stop at the tag, do not wait for EOF
        while re.search(re.escape(tag).encode() + rb'\d+', buf) is None:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                buf += b'<<TIMEOUT>>'
                break
            if not chunk:
                break
            buf += chunk
        s.close()
        text = buf.decode('utf-8', 'replace').replace('\r', '')
        m = re.search(re.escape(tag) + r'(\d+)', text)
        if not m:
            return None, text
        return int(m.group(1)), text.split(tag, 1)[0]


# ----------------------------------------------------------------------------- HTTP
def request(method, target, body=b'', ctype=None, cookie=None, authorization=None, host=GUEST_IP):
    head = '%s %s HTTP/1.0\r\nHost: %s\r\n' % (method, target, host)
    if ctype:
        head += 'Content-Type: %s\r\n' % ctype
    if cookie:
        head += 'Cookie: %s\r\n' % cookie
    if authorization:
        head += 'Authorization: %s\r\n' % authorization
    if body or method == 'POST':
        head += 'Content-Length: %d\r\n' % len(body)
    head += 'Connection: close\r\n\r\n'
    return head.encode('ascii') + body


def multipart(field, filename, data):
    body = (('--%s\r\nContent-Disposition: form-data; name="%s"; filename="%s"\r\n'
             'Content-Type: application/octet-stream\r\n\r\n' % (BOUNDARY, field, filename)).encode('ascii')
            + data + ('\r\n--%s--\r\n' % BOUNDARY).encode('ascii'))
    return body, 'multipart/form-data; boundary=%s' % BOUNDARY


def exchange(port, raw, timeout=90):
    """Send one request, read until close. Returns (response bytes or None, error text)."""
    try:
        s = socket.create_connection(('127.0.0.1', port), timeout=timeout)
    except OSError as e:
        return None, 'connect failed: %s' % e
    s.settimeout(timeout)
    try:
        s.sendall(raw)
        out = []
        while True:
            try:
                chunk = s.recv(65536)
            except socket.timeout:
                out.append(b'<<receive timeout>>')
                break
            except ConnectionResetError:
                out.append(b'<<connection reset by peer>>')
                break
            if not chunk:
                break
            out.append(chunk)
        return b''.join(out), ''
    except (ConnectionResetError, BrokenPipeError) as e:
        return None, 'send/recv failed: %s' % e
    finally:
        s.close()


def split(resp):
    head, _, body = resp.partition(b'\r\n\r\n')
    return head.decode('iso-8859-1'), body


def status_of(resp):
    if not resp:
        return None
    m = re.search(rb'HTTP/\d\.\d (\d+)', resp.split(b'\r\n', 1)[0])
    return int(m.group(1)) if m else None


def http(port, method, target, retries=8, retry_sleep=3, **kw):
    """Request with retry: ix3000 accepts :80 a moment before its request loop is ready and resets
    the first connection(s). Returns (response or None, attempts)."""
    raw = request(method, target, **kw)
    resp, err = None, ''
    for attempt in range(retries):
        resp, err = exchange(port, raw)
        if resp and b'HTTP/' in resp[:16]:
            return resp, attempt + 1
        time.sleep(retry_sleep)
    return resp, retries


def cookies_of(head):
    return '; '.join(m.group(1) for m in re.finditer(r'(?im)^set-cookie:\s*([^;\r\n]+)', head))


def render(resp):
    """Response as printable text (headers verbatim, body with non-printables escaped)."""
    head, body = split(resp)
    text = head + '\r\n\r\n'
    if body:
        text += body.decode('utf-8', 'backslashreplace') if len(body) < 4000 else '<%d bytes body> %s...' % (len(body), body[:200].decode('utf-8', 'backslashreplace'))
    return text


class Log:
    """probes.txt: every step with its request line, raw response and timing."""

    def __init__(self, path):
        self.f = open(path, 'a', buffering=1)
        self.n = 0

    def __call__(self, text):
        for line in (text if text.endswith('\n') else text + '\n').splitlines(True):
            self.f.write(line if line.endswith('\n') else line + '\n')

    def step(self, title, raw, resp, err='', extra=''):
        self.n += 1
        head = split(raw)[0] if raw else ''
        self('\n### step %d: %s\n' % (self.n, title))
        if raw:
            self('$ request (via hostfwd 127.0.0.1 -> %s:80):\n%s\n' % (GUEST_IP, head))
        if extra:
            self(extra.rstrip('\n') + '\n')
        if resp:
            self('--- response (%d bytes):\n%s' % (len(resp), render(resp)))
        else:
            self('--- no response: %s' % err)
        self.f.flush()
        return self.n


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest_header(challenge, method, uri, username, password, nc=1, cnonce='0a4f1136'):
    """RFC 7616 Digest (MD5, qop="auth") response for a `WWW-Authenticate: Digest ...` challenge."""
    kv = {k.lower(): (a or b) for k, a, b in re.findall(r'(\w+)\s*=\s*(?:"([^"]*)"|([^\s,]+))', challenge)}
    realm, nonce, qop, opaque = kv['realm'], kv['nonce'], kv.get('qop', ''), kv.get('opaque', '')
    ha1 = hashlib.md5(('%s:%s:%s' % (username, realm, password)).encode()).hexdigest()
    ha2 = hashlib.md5(('%s:%s' % (method, uri)).encode()).hexdigest()
    resp = hashlib.md5(('%s:%s:%08x:%s:%s:%s' % (ha1, nonce, nc, cnonce, qop or 'auth', ha2)).encode()).hexdigest()
    return ('Digest username="%s", realm="%s", nonce="%s", uri="%s", qop=%s, nc=%08x, cnonce="%s", response="%s"%s'
            % (username, realm, nonce, uri, qop or 'auth', nc, cnonce, resp, ', opaque="%s"' % opaque if opaque else ''))


def challenge_of(resp):
    m = re.search(r'(?im)^www-authenticate:\s*(.+?)\r?$', split(resp)[0]) if resp else None
    return m.group(1).strip() if m else None


class DigestAuth:
    """Caches the last challenge; nc is incremented per request that reuses the nonce."""

    def __init__(self, user, password):
        self.user, self.password, self.challenge, self.nc = user, password, None, 0

    def header(self, method, uri):
        if not self.challenge:
            return None
        self.nc += 1
        return digest_header(self.challenge, method, uri, self.user, self.password, self.nc)

    def learn(self, resp):
        ch = challenge_of(resp)
        if ch:
            self.challenge, self.nc = ch, 0
        return bool(ch)
