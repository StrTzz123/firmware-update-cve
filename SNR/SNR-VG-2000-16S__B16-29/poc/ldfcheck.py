#!/usr/bin/env python3
"""ldfcheck.py <package.tar.gz | ldf file> [more files ...]

Prints the 0x30-byte "ldf" header of each container and recomputes the CRC-16/XMODEM (poly 0x1021,
init 0) over the stored bytes behind the header, i.e. the gzip stream. For a vendor tar.gz the
outer `package` manifest and the named container are read from the archive.
"""
import gzip, hashlib, io, struct, sys, tarfile


def crc16_xmodem(b):
    crc = 0
    for c in b:
        crc ^= c << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xffff if crc & 0x8000 else (crc << 1) & 0xffff
    return crc


def show(name, d):
    w = struct.unpack('>12I', d[:0x30])
    date = w[3]
    print('%s: file=%d bytes sha256=%s' % (name, len(d), hashlib.sha256(d).hexdigest()))
    print('  +0x00 length=0x%08X (%d, stored bytes=%d)  +0x04=0x%08X  +0x08 type=0x%08X'
          % (w[0], w[0], len(d) - 0x30, w[1], w[2]))
    print('  +0x0c date=%04d-%02d-%02d  +0x10 build=0x%08X  +0x14 version=%d  name=%r'
          % (date >> 16, (date >> 8) & 0xff, date & 0xff, w[4], w[5], d[0x1c:0x30].rstrip(b'\0')))
    print('  +0x18 stored=0x%04X  crc16/xmodem(stored bytes)=0x%04X  -> %s'
          % (w[6], crc16_xmodem(d[0x30:]), 'OK' if w[6] == crc16_xmodem(d[0x30:]) else 'MISMATCH'))


for arg in sys.argv[1:]:
    if arg.endswith('.tar.gz'):
        with tarfile.open(arg, 'r:gz') as t:
            names = [n for n in t.getnames() if n.endswith('.ldf')]
            for n in names:
                show('%s!%s' % (arg.rsplit('/', 1)[-1], n), t.extractfile(n).read())
    else:
        show(arg.rsplit('/', 1)[-1], open(arg, 'rb').read())
