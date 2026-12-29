"""Raw-HTTP helpers shared by the B06-13 PoC stages (exact request/response bytes are logged)."""
import socket, time, json, re
from pathlib import Path
def _complete(buf):
    h, _, b = buf.partition(b'\r\n\r\n')
    if not _: return False
    if re.search(rb'(?im)^transfer-encoding:\s*chunked', h): return b'\r\n0\r\n\r\n' in b or b.endswith(b'0\r\n\r\n')
    m = re.search(rb'(?im)^content-length:\s*(\d+)', h)
    if m: return len(b) >= int(m.group(1))
    return True
class Client:
    def __init__(self, ctx, tag):
        self.port = ctx['port']; self.dir = Path(ctx['out']) / tag; self.dir.mkdir(exist_ok=True)
        self.n = 0; self.logf = open(self.dir / 'transcript.txt', 'ab'); self.sock = None
    def _connect(self):
        s = socket.create_connection(('127.0.0.1', self.port), timeout=10); s.settimeout(10); self.sock = s; return s
    def raw(self, method, path, headers=None, body=b'', timeout=10.0, tag=None, quiet=False, keep=False):
        """Send one request. keep=True reuses a TCP connection when the device allows it."""
        self.n += 1; tag = tag or ('%03d' % self.n)
        hdr = [h for h in (headers or []) if not h.lower().startswith('connection')]
        hdr.append('Connection: keep-alive' if keep else 'Connection: close')
        if body is not None and not any(h.lower().startswith('content-length') for h in hdr): hdr.append('Content-Length: %d' % len(body))
        req = ('%s %s HTTP/1.1\r\n' % (method, path) + ''.join(h + '\r\n' for h in hdr) + '\r\n').encode() + (body or b'')
        if keep and self.sock is None: self._connect()
        elif self.sock is None: self._connect()
        t = time.time(); buf = b''; state = 'ok'
        try:
            self.sock.sendall(req)
            while True:
                d = self.sock.recv(65536)
                if not d: state = 'closed'; break
                buf += d
                if _complete(buf): break
                if len(buf) > 400000: state = 'oversize'; break
        except socket.timeout:
            buf += b'[[recv timeout]]'; state = 'timeout'
        except (ConnectionResetError, BrokenPipeError) as e:
            buf += ('[[%s]]' % e).encode(); state = 'reset'
        dt = time.time() - t
        if not keep or state != 'ok' or re.search(rb'(?im)^connection:\s*close', buf.split(b'\r\n\r\n')[0]):
            self.sock.close(); self.sock = None
        head, _, body_ = buf.partition(b'\r\n\r\n')
        status = head.split(b'\r\n')[0].decode('latin1') if head else '(no response)'
        if not quiet:
            with open(self.dir / ('%s.req.txt' % tag), 'wb') as f: f.write(req)
            with open(self.dir / ('%s.resp.raw' % tag), 'wb') as f: f.write(buf)
        self.logf.write(('--- %s  %s %s  (%.3fs, %d bytes, %s)\n> ' % (tag, method, path.split('?')[0], dt, len(buf), state)).encode())
        shown = req if len(req) <= 1500 else req[:900] + b'...[%d body bytes omitted]' % (len(req) - 900)
        self.logf.write(shown.replace(b'\r\n', b'\n> ') + b'\n')
        self.logf.write(b'< ' + buf[:400].replace(b'\r\n', b'\n< ') + (b'\n< ...(%d more bytes)' % (len(buf) - 400) if len(buf) > 400 else b'') + b'\n\n')
        self.logf.flush()
        return status, head, body_, buf, dt, state
def api(c, method, path, pin, obj=None, date=None, **kw):
    h = ['Host: 192.168.0.100:25000', 'Accept: application/json']
    if obj is not None: h.append('Content-Type: application/json')
    body = json.dumps(obj, separators=(',', ':')).encode() if obj is not None else b''
    q = '%s?Pin=%s&Date=%d' % (path, pin, date if date is not None else int(time.time() * 1000) % 100000000)
    return c.raw(method, q, h, body, **kw)
