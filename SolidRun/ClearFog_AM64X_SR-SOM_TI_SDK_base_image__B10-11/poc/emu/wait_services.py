#!/usr/bin/env python3
"""wait_services.py — wait until the emulated device's telnetd (23) and dropbear (22) really answer.

usage: wait_services.py <host> <telnet_port> <ssh_port> <timeout_s> [log]
Polls both forwarded ports; succeeds only when telnetd sends its IAC negotiation + issue banner and dropbear
sends its "SSH-2.0-..." identification line (a QEMU hostfwd port accepts connections before the guest listens,
so a plain TCP connect is not enough).
"""
import socket, sys, time

host, tport, sport, timeout = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])
log = open(sys.argv[5], "a") if len(sys.argv) > 5 else sys.stdout

def grab(port, wait):
    try:
        s = socket.create_connection((host, port), timeout=3)
    except OSError as e:
        return b""
    s.settimeout(wait)
    out = b""
    try:
        while len(out) < 256:
            d = s.recv(256)
            if not d:
                break
            out += d
    except socket.timeout:
        pass
    s.close()
    return out

t0 = time.time()
while time.time() - t0 < timeout:
    tb = grab(tport, 2.0)
    sb = grab(sport, 2.0)
    if tb.startswith(b"\xff") and sb.startswith(b"SSH-2.0-"):
        msg = "%.0fs after start: telnetd=%r... dropbear=%r\n" % (time.time() - t0, tb[:24], sb.split(b"\r\n")[0])
        log.write(msg); log.flush()
        print(msg.strip()); sys.exit(0)
    time.sleep(3)
print("timeout: telnetd=%r dropbear=%r" % (tb[:24], sb[:24])); sys.exit(1)
