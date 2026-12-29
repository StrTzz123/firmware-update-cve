#!/usr/bin/env python3
"""Extract the EOCD-less, truncated ZIP application package (Tenvis 1.2.1.2.pkg).

Walks the local file headers (PK\x03\x04) directly, inflates each member when
needed and verifies the CRC.  The last member (web/plugin.exe) is truncated in
the official download; it is written as a partial file and reported.

usage: extract_pkg.py <firmware.pkg> <out_dir>
"""
import binascii
import struct
import sys
import zlib
from pathlib import Path

src, out = Path(sys.argv[1]), Path(sys.argv[2])
buf = src.read_bytes()
off = ok = bad = dirs = 0
while off < len(buf):
    sig, ver, flags, method, tm, dt, crc, csize, usize, nlen, xlen = struct.unpack_from('<4s5H3I2H', buf, off)
    assert sig == b'PK\x03\x04', (off, sig)
    assert not (flags & 0x9), 'encrypted / data-descriptor members not supported'
    name = buf[off + 30:off + 30 + nlen].decode()
    parts = name.split('/')
    assert name.startswith('mnt/') and '..' not in parts, name
    data_off = off + 30 + nlen + xlen
    end = data_off + csize
    path = out / name
    if name.endswith('/'):
        path.mkdir(parents=True, exist_ok=True)
        dirs += 1
        off = end
        continue
    path.parent.mkdir(parents=True, exist_ok=True)
    if end > len(buf):
        raw = buf[data_off:]
        status = 'TRUNCATED'
    else:
        raw = buf[data_off:end]
        status = 'OK'
    if method == 8:
        try:
            data = zlib.decompressobj(-15).decompress(raw, usize)
        except zlib.error:
            data = b''
    else:
        assert method == 0, method
        data = raw
    if status == 'OK':
        assert len(data) == usize and binascii.crc32(data) == crc, name
        ok += 1
    else:
        bad += 1
    path.write_bytes(data)
    if status != 'OK':
        print(f'{status} {off:#x} {name} extracted={len(data)} declared={usize} '
              f'crc_expected={crc:08x} missing={end - len(buf)}')
    off = end
print(f'valid_files={ok} truncated_files={bad} dirs={dirs}')
print('central_directory_signature', buf.rfind(b'PK\x01\x02'),
      'end_of_central_directory_signature', buf.rfind(b'PK\x05\x06'))
