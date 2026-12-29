#!/usr/bin/env python3
"""Build a newc initramfs from an extracted Uniview userland plus lab files (stdlib only).

usage: python3 -I make_initramfs.py <rootfs_dir> <adds.json> <out.cpio.gz>

adds.json = {"files": {"lab/init": ["host/path", "0755"], ...},
             "inittab_append": "\n::once:/lab/poc.sh\n"}     (optional)

Vendor ELF binaries are never touched. The only vendor file changed is etc/inittab
(one appended line that starts the lab driver after the vendor boot sequence).
"""
import gzip
import json
import os
import stat
import sys
from pathlib import Path

root, adds_path, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
adds = json.loads(adds_path.read_text())
ino = 0
with gzip.open(out, 'wb', compresslevel=1) as fh:
    def put(name, md, data=b'', mtime=0, dev=(0, 0), nlink=None):
        global ino
        ino += 1
        name = os.fsencode(name) + b'\0'
        nl = nlink if nlink is not None else (2 if stat.S_ISDIR(md) else 1)
        vals = [ino, md, 0, 0, nl, int(mtime), len(data), 0, 0, *dev, len(name), 0]
        hdr = b'070701' + b''.join(b'%08x' % v for v in vals) + name
        fh.write(hdr + b'\0' * (-len(hdr) % 4))
        fh.write(data + b'\0' * (-len(data) % 4))

    tail = adds.get('inittab_append', '').encode()
    tails = {k: v.encode() for k, v in adds.get('append', {}).items()}
    for p in sorted(root.rglob('*')):
        rel = str(p.relative_to(root))
        st = p.lstat()
        if stat.S_ISLNK(st.st_mode):
            data = os.fsencode(os.readlink(p))
        elif stat.S_ISREG(st.st_mode):
            data = p.read_bytes()
            if tail and rel == 'etc/inittab':
                data += tail
            if rel in tails:                      # lab-only additions, e.g. a hosts entry
                data += tails[rel]
        elif stat.S_ISDIR(st.st_mode):
            data = b''
        else:
            raise ValueError(p)
        put(rel, st.st_mode, data, st.st_mtime)
    dirs = set()
    for name, (src, mode) in adds['files'].items():
        parent = os.path.dirname(name)
        while parent and parent not in dirs:
            dirs.add(parent)
            parent = os.path.dirname(parent)
    for d in sorted(dirs):
        put(d, stat.S_IFDIR | 0o755)
    for name, (src, mode) in adds['files'].items():
        put(name, stat.S_IFREG | int(mode, 8), Path(src).read_bytes())
    put('dev/console', stat.S_IFCHR | 0o600, dev=(5, 1))
    put('dev/null', stat.S_IFCHR | 0o666, dev=(1, 3))
    put('TRAILER!!!', 0)
print(out, out.stat().st_size, 'bytes,', ino, 'entries')
