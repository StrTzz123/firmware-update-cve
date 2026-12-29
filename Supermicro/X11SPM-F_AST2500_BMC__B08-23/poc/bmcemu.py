#!/usr/bin/env python3
"""Driver for full-system emulation of the Supermicro X11 AST2500 BMC firmware (QEMU -M ast2500-evb).

Provides: QEMU launch, serial-console access (TCP loopback) and a minimal GDB remote-serial-protocol
client (stdlib only) used to inspect guest memory / deliver KCS messages to the vendor U-Boot
update engine (QEMU does not model the AST2500 KCS host-interface registers).

Everything here only talks to the local QEMU process; no network access beyond 127.0.0.1.
"""
import os, socket, subprocess, sys, time, threading

QEMU = "qemu-system-arm"

# link-time addresses in the vendor U-Boot (flash offset == VA: it runs XIP at 0x0)
UB_BASE = 0x4ABBC          # update-engine context
CTX_STRIDE = 0xD0          # per-KCS-channel context stride
STAGE_PTR = 0x35568        # variable holding the DDR staging-buffer base
MSG_LEN_OFF = 0xC2         # [ctx+0xC2] = received message length
MSG_BUF = UB_BASE + 2      # message bytes: [2]=netFn/lun, [3]=cmd, [4..]=data
MSG_COMPLETE = UB_BASE + 0x48C   # "message complete" flag consumed by kcs_poll()
UCBURN = UB_BASE + 0x46C
BLKCOUNT = UB_BASE + 0x464
RECEIVED = UB_BASE + 0x460
BURNADDR = UB_BASE + 0x270
IMAGESIZE = UB_BASE + 0x278
BLKNO = UB_BASE + 0x27C
COUNT = UB_BASE + 0x27D
POLL_CALL = 0x27F44        # `bl kcs_isr` inside kcs_poll() (0x27f18): hit once per idle-loop iteration


def free_port():
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def gdb_enabled(cmdline):
    return any(a == "-gdb" for a in cmdline)


def hexdump(b, base=0):
    out = []
    for i in range(0, len(b), 16):
        row = b[i:i + 16]
        out.append("%08x: %-48s |%s|" % (base + i, " ".join("%02x" % x for x in row),
                                         "".join(chr(x) if 32 <= x < 127 else "." for x in row)))
    return "\n".join(out)


class RSP:
    """Minimal GDB remote serial protocol client (system-mode QEMU gdbstub)."""

    def __init__(self, addr, timeout=20.0):
        self.s = socket.create_connection(addr, timeout=timeout)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # avoid 40 ms Nagle/delayed-ACK stalls
        self.s.settimeout(timeout)
        self.buf = b""
        self.timeout = timeout
        self.noack = False

    def _fill(self, timeout=None):
        if timeout is not None:
            self.s.settimeout(timeout)
        try:
            chunk = self.s.recv(65536)
        except socket.timeout:
            raise TimeoutError("gdbstub: recv timeout")
        finally:
            self.s.settimeout(self.timeout)
        if not chunk:
            raise EOFError("gdbstub: connection closed")
        self.buf += chunk

    def _send_payload(self, payload):
        csum = sum(payload) & 0xFF
        self.s.sendall(b"$" + payload + b"#" + ("%02x" % csum).encode())

    def read_reply(self, timeout=None):
        """Read one packet (skips '+'/'-' acks)."""
        while True:
            i = self.buf.find(b"$")
            if i >= 0:
                j = self.buf.find(b"#", i + 1)
                if j >= 0 and len(self.buf) >= j + 3:
                    data = self.buf[i + 1:j]
                    self.buf = self.buf[j + 3:]
                    if not self.noack:
                        self.s.sendall(b"+")
                    return data
            self.buf = self.buf.lstrip(b"+-")
            self._fill(timeout)

    def cmd(self, payload, timeout=None):
        if isinstance(payload, str):
            payload = payload.encode()
        # drain stray async packets (e.g. old stop replies) is the caller's job
        self._send_payload(payload)
        return self.read_reply(timeout)

    def raw(self, b):
        self.s.sendall(b)

    def interrupt(self, timeout=10.0):
        self.raw(b"\x03")
        return self.read_reply(timeout)

    def cont(self):
        self._send_payload(b"c")

    def cont_wait(self, timeout=None):
        self._send_payload(b"c")
        return self.read_reply(timeout)

    def read_mem(self, addr, n):
        out = b""
        while n > 0:
            chunk = min(n, 2048)
            r = self.cmd("m%x,%x" % (addr, chunk))
            if r.startswith(b"E"):
                raise IOError("gdbstub read_mem error at %#x: %s" % (addr, r.decode()))
            out += bytes.fromhex(r.decode())
            addr += chunk
            n -= chunk
        return out

    def u32(self, addr):
        return int.from_bytes(self.read_mem(addr, 4), "little")

    def u8(self, addr):
        return self.read_mem(addr, 1)[0]

    def write_mem(self, addr, data):
        r = self.cmd("M%x,%x:%s" % (addr, len(data), data.hex()))
        if r != b"OK":
            raise IOError("gdbstub write_mem error at %#x: %s" % (addr, r.decode()))

    def regs(self):
        r = self.cmd("g").decode()
        n = len(r) // 8
        # QEMU's gdbstub returns each 32-bit register in target (little-endian) byte order
        return [int.from_bytes(bytes.fromhex(r[i * 8:(i + 1) * 8]), "little") for i in range(n)]

    def set_reg(self, idx, val):
        r = self.cmd("P%x=%s" % (idx, ("%08x" % (val & 0xFFFFFFFF)).encode()))
        return r == b"OK"

    def fast(self):
        """No-ack mode: saves one tiny TCP segment per packet."""
        if self.cmd("QStartNoAckMode") == b"OK":
            self.noack = True
        return self.noack

    def bp_set(self, addr, kind=4):
        # use hardware breakpoints (Z1): software breakpoints (Z0) make QEMU 10.2.1's gdbstub hang here
        return self.cmd("Z1,%x,%x" % (addr, kind))

    def bp_del(self, addr, kind=4):
        return self.cmd("z1,%x,%x" % (addr, kind))


class Console:
    """Serial console (TCP loopback socket), with a background reader keeping the full log."""

    def __init__(self, addr, logfile=None):
        self.s = socket.create_connection(addr, timeout=20.0)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.s.settimeout(None)
        self.buf = bytearray()
        self.lock = threading.Lock()
        self.logfile = open(logfile, "wb") if logfile else None
        self.dead = False
        self.t = threading.Thread(target=self._reader, daemon=True)
        self.t.start()

    def _reader(self):
        while True:
            try:
                chunk = self.s.recv(65536)
            except OSError:
                break
            if not chunk:
                break
            with self.lock:
                self.buf += chunk
                if self.logfile:
                    self.logfile.write(chunk)
                    self.logfile.flush()
        self.dead = True

    def send(self, data):
        if isinstance(data, str):
            data = data.encode()
        try:
            self.s.sendall(data)
        except OSError:
            pass                      # QEMU exited (guest reset with -no-reboot): nothing to send to

    def snapshot(self):
        with self.lock:
            return bytes(self.buf)

    def expect(self, pattern, timeout=60.0, start=None):
        """Wait until `pattern` (bytes) appears in the log at/after `start` (default: end of current log).
        Returns (index_of_match, bytes_from_start_to_end_of_match)."""
        if isinstance(pattern, str):
            pattern = pattern.encode()
        if start is None:
            start = len(self.snapshot())
        deadline = time.time() + timeout
        while True:
            data = self.snapshot()
            i = data.find(pattern, start)
            if i >= 0:
                return i, data[start:i + len(pattern)]
            if time.time() > deadline:
                raise TimeoutError("console: timeout waiting for %r; tail=%r" % (pattern, data[-300:]))
            if self.dead:
                raise EOFError("console closed")
            time.sleep(0.02)


class Vm:
    def __init__(self, workdir, flash_src, name="vm", extra_args=(), gdb=True, hostfwd=()):
        self.dir = workdir
        os.makedirs(workdir, exist_ok=True)
        self.flash = os.path.join(workdir, "flash.bin")
        self._copy(flash_src, self.flash)
        self.con_port = free_port()
        self.gdb_port = free_port()
        self.con_addr = ("127.0.0.1", self.con_port)
        self.gdb_addr = ("127.0.0.1", self.gdb_port)
        self.serial_log = os.path.join(workdir, "uart_console.log")
        args = [QEMU, "-M", "ast2500-evb", "-m", "512", "-display", "none", "-monitor", "none",
                "-drive", "file=%s,format=raw,if=mtd" % self.flash,
                "-serial", "tcp:127.0.0.1:%d,server=on,wait=off" % self.con_port,
                "-pidfile", os.path.join(workdir, "qemu.pid"), "-no-reboot"]
        if gdb:
            args += ["-S", "-gdb", "tcp:127.0.0.1:%d,server=on,wait=off" % self.gdb_port]
        if hostfwd:
            args += ["-nic", "user,model=ftgmac100," + ",".join("tcp:127.0.0.1:%d-:%d" % (h, g) for h, g in hostfwd)]
        args += list(extra_args)
        self.cmdline = args
        self.qemu_log = open(os.path.join(workdir, "qemu_stderr.log"), "wb")
        self.p = subprocess.Popen(args, stdout=self.qemu_log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        self.con = None
        self.rsp = None
        assert gdb_enabled(args) == gdb

    @staticmethod
    def _copy(src, dst):
        with open(src, "rb") as f, open(dst, "wb") as g:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                g.write(b)

    def wait_port(self, addr, timeout=20.0):
        deadline = time.time() + timeout
        while True:
            if self.p.poll() is not None:
                raise RuntimeError("qemu exited rc=%s" % self.p.returncode)
            try:
                probe = socket.create_connection(addr, timeout=1.0)
                probe.close()
                return
            except OSError:
                if time.time() > deadline:
                    raise TimeoutError("qemu is not listening on %r" % (addr,))
                time.sleep(0.05)

    def attach(self):
        self.wait_port(self.con_addr)
        self.con = Console(self.con_addr, self.serial_log)
        if gdb_enabled(self.cmdline):
            self.wait_port(self.gdb_addr)
            self.rsp = RSP(self.gdb_addr)
        return self

    def close(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(10)
            except subprocess.TimeoutExpired:
                self.p.kill()
                self.p.wait(5)
        if self.qemu_log:
            self.qemu_log.close()
        return self.p.returncode
