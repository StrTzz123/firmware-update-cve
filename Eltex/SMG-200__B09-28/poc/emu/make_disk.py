#!/usr/bin/env python3
"""B09-28 lab: build the emulated eMMC (four ext4 partitions holding the vendor fs / fs_upd trees),
exactly as the Codex bring-up did (make_disk.py in emulation_evidence/).

usage: make_disk.py <work_dir>      (needs <work>/payload/fs and <work>/payload/fs_upd, mkfs.ext4)
"""
import os, struct, subprocess, sys
from pathlib import Path

W = Path(sys.argv[1]).resolve()
os.chdir(W)
p = Path('emmc.raw')
sizes = [64, 512, 512, 512]                 # MiB
sources = [None, 'payload/fs', 'payload/fs_upd', None]
start = 2048
mbr = bytearray(512)
mbr[-2:] = b'\x55\xaa'
with p.open("wb") as f:
    f.truncate((1 + sum(sizes)) * 1024**2)
    for k, size in enumerate(sizes):
        n = size * 2048
        struct.pack_into('<B3sB3sII', mbr, 446 + k * 16, 0, b'\xfe\xff\xff', 0x83, b'\xfe\xff\xff', start, n)
        start += n
    f.write(mbr)
offset = 1024**2
for k, (size, source) in enumerate(zip(sizes, sources), 1):
    cmd = ['mkfs.ext4', '-q', '-F', '-m', '0', '-b', '4096', '-L', 'B09p%d' % k,
           '-O', '^orphan_file,^metadata_csum_seed,^64bit', '-E', 'nodiscard,offset=%d' % offset]
    if source:
        cmd.extend(['-d', source])
    cmd += [str(p), str(size * 256)]
    subprocess.run(cmd, check=True)
    offset += size * 1024**2
subprocess.run(['file', str(p)], check=True)
