#!/usr/bin/env python3
"""Parse the PBI .upg length-prefixed container (read-only on the firmware) and
extract every entry; then unpack the *.tar.xz entries.

usage: python -I unpack_upg.py <firmware.upg> <workdir>
Layout (all integers little-endian):
  [u32 ver_len][version string][u32 count]
  count x [u32 type][u8 flag][u32 name_len][name][u64 size][data]
"""
import hashlib
import re
import sys
import tarfile
from pathlib import Path

src = Path(sys.argv[1])
work = Path(sys.argv[2])
raw = work / 'payload'
raw.mkdir(parents=True, exist_ok=True)
size_total = src.stat().st_size
print('file', src, size_total, 'sha256', hashlib.sha256(src.read_bytes()).hexdigest())
with src.open('rb') as f:
    def n(k=4):
        v = f.read(k)
        assert len(v) == k
        return int.from_bytes(v, 'little')
    ver_len = n()
    version = f.read(ver_len).decode()
    count = n()
    print('header: ver_len=%d version=%r count=%d' % (ver_len, version, count))
    assert count < 1000
    for i in range(count):
        off = f.tell()
        typ, flag = n(), n(1)
        name = f.read(n()).decode()
        size = n(8)
        data_off = f.tell()
        assert re.fullmatch(r'[A-Za-z0-9_.-]+', name) and size <= size_total - data_off
        print('%2d hdr@0x%08X data@0x%08X size=%10d type=%d flag=%d %s' % (i, off, data_off, size, typ, flag, name), flush=True)
        with (raw / name).open('xb') as out:
            out.write(f.read(size))
    print('end offset 0x%X, file size 0x%X, exact EOF: %s' % (f.tell(), size_total, f.tell() == size_total))

for archive in sorted(raw.glob('*.tar.xz')):
    dest = work / 'trees' / archive.name[:-7]
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, mode='r|xz') as t:
        for member in t:
            t.extract(member, dest, filter='data')
    print(archive.name, sorted(x.name for x in dest.iterdir())[:18], flush=True)
