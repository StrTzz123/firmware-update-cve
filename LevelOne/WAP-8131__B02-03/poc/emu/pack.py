#!/usr/bin/env python3
"""Assemble the initramfs (newc cpio, gzip) for the full-system run, without creating device
nodes on the host: the extracted vendor rootfs becomes /, plus a /lab directory with the
guest-side lab scripts, kernel modules and board data.

usage: pack.py <rootfs_dir> <lab_dir> <out.cpio.gz>
"""
import gzip, os, stat, sys
from pathlib import Path

root = Path(sys.argv[1]); lab = Path(sys.argv[2]); out = Path(sys.argv[3])
assert not (root / 'lab').exists()
fp = gzip.GzipFile(str(out), 'wb', compresslevel=2, mtime=0)
ino = 0

def add(name, mode, data=b'', major=0, minor=0, mtime=0, nlink=1):
    global ino
    ino += 1
    n = os.fsencode(name) + b'\0'
    header = b'070701' + b''.join(b'%08x' % i for i in (ino, mode, 0, 0, nlink, mtime, len(data), 0, 0, major, minor, len(n), 0))
    fp.write(header + n + bytes(-(len(header) + len(n)) % 4))
    fp.write(data + bytes(-len(data) % 4))

def tree(d, prefix):
    for f in sorted(d.iterdir()):
        name = prefix + f.name
        st = f.lstat(); mode = st.st_mode
        if stat.S_ISDIR(mode):
            add(name, mode, mtime=int(st.st_mtime)); tree(f, name + '/')
        elif stat.S_ISLNK(mode):
            add(name, mode, os.fsencode(os.readlink(f)), mtime=int(st.st_mtime))
        elif stat.S_ISREG(mode):
            add(name, mode, f.read_bytes(), mtime=int(st.st_mtime))
        else:
            raise ValueError(f)

tree(root, '')
add('dev', stat.S_IFDIR | 0o755)
add('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
add('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
add('lab', stat.S_IFDIR | 0o755)
tree(lab, 'lab/')
add('TRAILER!!!', 0)
fp.close()
print('%d archive records; %d compressed bytes -> %s' % (ino, out.stat().st_size, out))
