"""Minimal GDB-RSP client for the QEMU 10.2.1 gdbstub (hardware breakpoints only, no-ack mode)."""
import socket, struct
class RSP:
    def __init__(self, port):
        self.s = socket.create_connection(('127.0.0.1', port), timeout=20)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.noack = False
    def _send(self, data):
        self.s.sendall(b'$' + data + b'#' + ('%02x' % (sum(data) & 0xff)).encode())
    def _recv(self):
        buf = b''
        while True:
            d = self.s.recv(65536)
            if not d: raise EOFError('gdbstub closed')
            buf += d
            if b'$' in buf:
                i = buf.index(b'$')
                if b'#' in buf[i:]:
                    j = buf.index(b'#', i)
                    if len(buf) >= j + 3:
                        if not self.noack: self.s.sendall(b'+')
                        return buf[i + 1:j]
    def cmd(self, data):
        if isinstance(data, str): data = data.encode()
        # swallow stale acks/outputs
        self._send(data); r = self._recv()
        return r
    def start(self):
        r = self.cmd(b'QStartNoAckMode')
        if r == b'OK': self.noack = True
        return r
    def regs(self):
        r = self.cmd(b'g')
        v = bytes.fromhex(r.decode())
        return list(struct.unpack('<16I', v[:64])) + [struct.unpack('<I', v[64:68])[0]]
    def mem(self, addr, n):
        r = self.cmd(b'm%x,%x' % (addr, n))
        if r.startswith(b'E'): return None
        return bytes.fromhex(r.decode())
    def bph(self, addr, on=True, kind=2):
        return self.cmd(b'%s1,%x,%x' % (b'Z' if on else b'z', addr, kind))
    def go(self):            # continue; returns immediately (reply arrives on next stop)
        self._send(b'c')
    def stop_reply(self, timeout=20.0):
        self.s.settimeout(timeout)
        try: return self._recv()
        finally: self.s.settimeout(20.0)
    def resume(self, addr, kind=2):   # step over the breakpoint hit at addr
        self.bph(addr, False, kind); self.cmd(b's'); self.bph(addr, True, kind); self.go()
