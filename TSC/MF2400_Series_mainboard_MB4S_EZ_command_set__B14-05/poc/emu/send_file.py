"""Deliver a print job / update stream to the emulated printer through a QEMU hostfwd port."""
import socket, sys, time
mode, port, gport, path, log = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4], sys.argv[5]
data = open(path, 'rb').read()
out = open(log, 'w')
def p(*a):
    print(*a, file=out); out.flush()
t0 = time.time()
s = socket.socket(); s.settimeout(9.0)
try:
    s.connect(('127.0.0.1', port)); p('connect() to 127.0.0.1:%d ok (hostfwd -> 10.0.2.15:%d)' % (port, gport))
    if mode == 'raw':
        s.sendall(data); p('sendall() %d bytes: %r... (raw print channel)' % (len(data), data[:40]))
    elif mode == 'lpr':
        s.sendall(b'\x02lp\n'); r = s.recv(1); p('LPR receive-job: queue status %r' % r)
        s.sendall(b'\x03%d b14\n' % len(data) + data + b'\x00'); r = s.recv(1); b = s.recv(4096); p('LPR data: status %r extra %r' % (r, b))
    try:
        s.shutdown(socket.SHUT_WR)
        resp = s.recv(4096); p('after half-close: recv -> %r' % resp[:300])
    except Exception as e:
        p('after half-close: %r' % e)
except Exception as e:
    p('ERROR %r' % e)
p('elapsed %.2f s' % (time.time() - t0))
