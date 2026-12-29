#!/usr/bin/env python3
"""Pack a directory tree into a gzipped newc-format initramfs (no cpio binary needed).

usage: mkinitramfs.py <rootfs_dir> <out.cpio.gz>
All entries are recorded as root-owned (uid/gid 0), setuid bits dropped.
"""
import gzip, os, stat, sys

root, out = os.path.abspath(sys.argv[1]), sys.argv[2]
ino = 100


def entry(name, mode, typ, data=b'', link=''):
    global ino
    ino += 1
    namesize = len(name) + 1
    hdr = b'070701' + b'%08x' * 13 % (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, namesize, 0)
    blob = hdr + name.encode() + b'\0'
    blob += b'\0' * (-len(blob) % 4)
    blob += data + b'\0' * (-len(data) % 4)
    return blob


def walk(dst):
    st = os.lstat(dst)
    name = '.' + dst[len(root):]
    if stat.S_ISLNK(st.st_mode):
        return entry(name, 0o120777, 0, os.readlink(dst).encode())
    if stat.S_ISDIR(st.st_mode):
        blob = entry(name, 0o40755, 0)
        for n in sorted(os.listdir(dst)):
            blob += walk(os.path.join(dst, n))
        return blob
    if stat.S_ISREG(st.st_mode):
        with open(dst, 'rb') as f:
            data = f.read()
        return entry(name, 0o100000 | (st.st_mode & 0o755 if st.st_mode & 0o100 else 0o644), 0, data)
    return b''


total = 0
with open(out, 'wb') as raw:
    with gzip.GzipFile(fileobj=raw, mode='wb', compresslevel=1, mtime=0) as gz:
        gz.write(walk(root))
        gz.write(entry('TRAILER!!!', 0, 0))
        gz.write(b'\0' * (-ino % 512))
print('initramfs written: %s (%d bytes)' % (out, os.path.getsize(out)))
