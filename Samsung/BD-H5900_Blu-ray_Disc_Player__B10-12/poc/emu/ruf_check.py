#!/usr/bin/env python3
"""Static re-verification of the B10-12 .RUF trailer (read-only)."""
import hashlib
import struct
import sys

ruf = open(sys.argv[1], 'rb').read()
n = len(ruf)
print('RUF size: %d bytes (0x%X)' % (n, n))

def find_all(tag):
    out = []
    p = 0
    while True:
        p = ruf.find(tag, p)
        if p < 0:
            break
        out.append(p)
        p += 1
    return out

for tag in (b'CHECKSUM_HEADER', b'CHECKSUM_TAIL', b'BINARY_INFO_HEADER', b'BINARY_INFO_TAIL',
            b'TARGET_IC_INFO_HEAD', b'TARGET_IC_INFO_TAIL', b'TARGET_BRANCH_INFO_HEAD',
            b'TARGET_BRANCH_INFO_TAIL', b'PACKIN_DATA_TABLE_HEADER', b'XoRS', b'SRoX'):
    hits = find_all(tag)
    print('%-26s count=%d offsets=%s' % (tag.decode(), len(hits), [hex(h) for h in hits[:6]]))

ch = ruf.rfind(b'CHECKSUM_HEADER')
ct = ruf.rfind(b'CHECKSUM_TAIL')
assert ch < ct
embedded = ruf[ch + len(b'CHECKSUM_HEADER'):ct].strip()
print('CHECKSUM_HEADER at 0x%X, CHECKSUM_TAIL at 0x%X' % (ch, ct))
print('embedded digest (between markers, stripped): %r' % embedded)
print('trailer after CHECKSUM_HEADER (%d bytes): %r' % (n - ch, ruf[ch:]))

md5 = hashlib.md5()
with open(sys.argv[1], 'rb') as f:
    left = ch
            # hash exactly the range [0, CHECKSUM_HEADER)
    while left > 0:
        b = f.read(min(1 << 20, left))
        if not b:
            break
        md5.update(b)
        left -= len(b)
calc = md5.hexdigest()
print('md5(RUF[0:0x%X])                 = %s' % (ch, calc))
print('md5(RUF[0:end of file])          = %s' % hashlib.md5(ruf).hexdigest())
print('MATCH embedded == md5(prefix)    : %s' % (calc.encode() == embedded))
