"""Minimal stdlib telnet client with a timestamped transcript (IAC negotiation handled).

Used by poc_vm.py against the emulated device only (127.0.0.1 host-forwarded port).
"""
import datetime
import re
import socket
import time

IAC, DONT, DO, WONT, WILL, SB, SE = 255, 254, 253, 252, 251, 250, 240
NAMES = {251: 'WILL', 252: 'WONT', 253: 'DO', 254: 'DONT'}
OPTS = {1: 'ECHO', 3: 'SGA', 18: 'TTYPE', 24: 'TERMTYPE', 39: 'NEW-ENVIRON'}


class Transcript:
    def __init__(self, path):
        self.f = open(path, 'w', encoding='utf-8', newline='\n')

    def __call__(self, kind, text):
        ts = datetime.datetime.now().strftime('%H:%M:%S.%f')[:-3]
        self.f.write('[%s] %-4s %s\n' % (ts, kind, text))
        self.f.flush()

    def note(self, text):
        self('NOTE', text)

    def close(self):
        self.f.close()


def printable(data):
    out = []
    for ch in data:
        if ch == 0x1b:
            out.append('\\e')
        elif ch == 13:
            out.append('\\r')
        elif ch == 10:
            out.append('\\n')
        elif 32 <= ch < 127:
            out.append(chr(ch))
        else:
            out.append('\\x%02x' % ch)
    return ''.join(out)


class Closed(Exception):
    pass


class Telnet:
    def __init__(self, host, port, tr, timeout=30):
        self.tr = tr
        self.sock = socket.create_connection((host, port), timeout=timeout)
        self.sock.settimeout(0.3)
        self.buf = b''      # payload waiting to be matched
        self.raw = b''      # partially parsed stream
        tr('CONN', 'tcp %s:%d' % (host, port))

    def _feed(self, data):
        self.raw += data
        out = bytearray()
        i, n = 0, len(self.raw)
        while i < n:
            b = self.raw[i]
            if b != IAC:
                out.append(b)
                i += 1
                continue
            if i + 1 >= n:
                break
            c = self.raw[i + 1]
            if c == IAC:
                out.append(IAC)
                i += 2
                continue
            if c in (DO, DONT, WILL, WONT):
                if i + 2 >= n:
                    break
                o = self.raw[i + 2]
                if c == DO and o == 24:
                    self.sock.sendall(bytes([IAC, WILL, 24]))
                elif c == DO:
                    self.sock.sendall(bytes([IAC, WONT, o]))
                elif c == DONT:
                    self.sock.sendall(bytes([IAC, WONT, o]))
                elif c == WILL:
                    self.sock.sendall(bytes([IAC, DO, o]))
                else:
                    self.sock.sendall(bytes([IAC, DONT, o]))
                self.tr('IAC ', '<- %s %s' % (NAMES[c], OPTS.get(o, str(o))))
                i += 3
                continue
            if c == SB:
                j = self.raw.find(bytes([IAC, SE]), i)
                if j < 0:
                    break
                sub = self.raw[i + 2:j]
                if sub[:2] == bytes([24, 1]):
                    self.sock.sendall(bytes([IAC, SB, 24, 0]) + b'xterm' + bytes([IAC, SE]))
                    self.tr('IAC ', '<- SB TTYPE SEND -> IS xterm')
                elif sub[:1] == bytes([39]):
                    self.sock.sendall(bytes([IAC, SB, 39, 0, IAC, SE]))
                    self.tr('IAC ', '<- SB NEW-ENVIRON SEND -> IS (empty)')
                else:
                    self.tr('IAC ', '<- SB %s' % printable(sub))
                i = j + 2
                continue
            self.tr('IAC ', '<- cmd %d' % c)
            i += 2
        self.raw = self.raw[i:]
        if out:
            self.buf += bytes(out)
            self.tr('RECV', printable(bytes(out)))

    def _recv(self, deadline):
        left = deadline - time.monotonic()
        if left <= 0:
            return False
        self.sock.settimeout(min(0.5, left))
        try:
            d = self.sock.recv(4096)
        except socket.timeout:
            return True
        except (ConnectionResetError, OSError) as e:
            raise Closed('socket error: %s' % e)
        if not d:
            raise Closed('peer closed the connection')
        self._feed(d)
        return True

    def read_until(self, patterns, timeout):
        """Return (data_before_and_including_match, match) or (None, None) on timeout.
        Raises Closed when the server drops the connection first."""
        deadline = time.monotonic() + timeout
        while True:
            for p in patterns:
                m = re.search(p, self.buf, re.S)
                if m:
                    res = self.buf[:m.end()]
                    self.buf = self.buf[m.end():]
                    return res, m
            if not self._recv(deadline):
                return None, None

    def send(self, text):
        data = text.encode()
        self.sock.sendall(data)
        self.tr('SEND', printable(data))

    def cmd(self, command, timeout=25):
        """Run one shell command; return (output_bytes, rc). Output keeps the terminal echo."""
        self.send(command + '; echo __RC_$?__\r\n')
        res, m = self.read_until([rb'__RC_(\d+)__\r?\n'], timeout)
        if res is None:
            return None, None
        return res[:m.start()], int(m.group(1))

    def drain(self, seconds):
        deadline = time.monotonic() + seconds
        try:
            while self._recv(deadline):
                pass
        except Closed:
            pass
        return self.buf

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass


def login(t, user, password, log=None):
    """Log in on a `login:` / `Password:` prompt.
    Returns True (shell reached), False ("Login incorrect") or None (no prompt/answer)."""
    try:
        res, _ = t.read_until([rb'ogin: ?$'], 60)
    except Closed:
        return None
    if res is None:
        if log:
            log('no login prompt')
        return None
    t.drain(0.4)
    t.send(user + '\r\n')
    try:
        res, _ = t.read_until([rb'Password: ?$'], 30)
    except Closed:
        return None
    if res is None:
        if log:
            log('no password prompt')
        return None
    t.drain(0.2)
    t.send(password + '\r\n')
    try:
        t.drain(3.5)          # "Login incorrect" at once, or banner + shell prompt
    except Closed:
        pass
    if b'Login incorrect' in t.buf:
        return False
    return True


def logout(t):
    try:
        t.send('exit\r\n')
        t.drain(4.0)
    except Closed:
        pass
    t.close()
