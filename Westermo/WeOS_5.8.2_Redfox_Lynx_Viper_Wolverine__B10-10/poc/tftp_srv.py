#!/usr/bin/env python3
"""Minimal read-only TFTP server (RFC 1350 + blksize/tsize options) for the B10-10 PoC.

Runs inside a private `unshare -Urn` network namespace that only has loopback, so it is
reachable only from the QEMU slirp user network of the PoC VM (guest -> 10.0.2.2:69).
Every request is logged to stdout. Usage: tftp_srv.py <root-dir>
"""
import socket, sys, os, time

root = os.path.abspath(sys.argv[1])
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
sock.bind(('0.0.0.0', 69))
sock.settimeout(0.5)
transfers = {}


def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)


def read_block(t, block):
    f = t.get('fh') or open(t['path'], 'rb')
    t['fh'] = f
    f.seek(block * t['blksize'])
    return f.read(t['blksize'])


log('tftp server ready, root', root)
while True:
    try:
        data, addr = sock.recvfrom(65536)
    except socket.timeout:
        data = None
    now = time.time()
    for k, t in list(transfers.items()):
        if now - t['last'] > 2.0:
            if t['retries'] > 20:
                log('TIMEOUT', k, t['name']); del transfers[k]; continue
            t['retries'] += 1
            if t.get('pending'):
                sock.sendto(t['pending'], k)
            t['last'] = now
    if data is None or len(data) < 2:
        continue
    op = data[:2]
    if op == b'\x00\x01':                                   # RRQ
        parts = data[2:].split(b'\0')
        name = parts[0].decode('latin1')
        mode = parts[1].decode('latin1') if len(parts) > 1 else '?'
        opts = {}
        kv = parts[2:]
        for i in range(0, len(kv) - 1, 2):
            if kv[i] == b'':
                break
            opts[kv[i].decode('latin1')] = kv[i + 1].decode('latin1')
        path = os.path.normpath(os.path.join(root, name))
        if not path.startswith(root + os.sep) or not os.path.isfile(path):
            log('RRQ', addr, name, 'NOT FOUND')
            sock.sendto(b'\x00\x05\x00\x01File not found\x00', addr)
            continue
        size = os.path.getsize(path)
        blksize = min(max(int(opts.get('blksize', '512') or 512), 8), 65464)
        t = dict(path=path, blksize=blksize, size=size, name=name, last=now, retries=0, oack=False)
        ack = []
        if 'blksize' in opts:
            ack += [b'blksize', str(blksize).encode()]
        if 'tsize' in opts:
            ack += [b'tsize', str(size).encode()]
        if ack:
            pkt = b'\x00\x06' + b'\0'.join(ack) + b'\0'
            t['oack'] = True
            log('RRQ', addr, name, 'mode', mode, 'opts', opts, 'size', size, '-> OACK', ack)
        else:
            pkt = b'\x00\x03\x00\x01' + read_block(t, 0)
            t['next'] = 2
            log('RRQ', addr, name, 'mode', mode, 'size', size, 'blksize', blksize)
        sock.sendto(pkt, addr)
        t['pending'] = pkt
        transfers[addr] = t
    elif op == b'\x00\x04':                                 # ACK
        t = transfers.get(addr)
        if not t:
            continue
        block = int.from_bytes(data[2:4], 'big')
        if t['oack']:
            t['oack'] = False
            block = 0
            t['next'] = 1
        elif block != (t['next'] - 1) % 65536:
            continue
        off = block * t['blksize']
        if off >= t['size']:
            log('DONE', addr, t['name'], t['size'], 'bytes')
            t['fh'].close()
            del transfers[addr]
            continue
        nxt = (block + 1) % 65536
        pkt = b'\x00\x03' + nxt.to_bytes(2, 'big') + read_block(t, nxt - 1)
        sock.sendto(pkt, addr)
        t.update(pending=pkt, next=nxt + 1, last=time.time(), retries=0)
    elif op == b'\x00\x05':                                 # ERROR from client
        log('ERROR from client', addr, data[4:].rstrip(b'\0'))
        transfers.pop(addr, None)
