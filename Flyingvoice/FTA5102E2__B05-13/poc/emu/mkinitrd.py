#!/usr/bin/env python3
"""Pack a directory tree into a newc cpio.gz initramfs (owner 0:0) with a few
device nodes, using only the Python standard library.

usage: mkinitrd.py <rootdir> <out.cpio.gz>
"""
import os, sys, stat, gzip

INO = 1

def entry(name, mode, data=b'', nlink=1, rmaj=0, rmin=0):
    global INO
    name = name.encode() + b'\0'
    fields = [INO, mode, 0, 0, nlink, 0, len(data), 0, 0, rmaj, rmin, len(name), 0]
    hdr = b'070701' + b''.join(b'%08x' % f for f in fields) + name
    out = hdr + b'\0' * (-len(hdr) % 4) + data + b'\0' * (-len(data) % 4)
    INO += 1
    return out

def pack(root, out):
    buf = bytearray()
    buf += entry('dev', stat.S_IFDIR | 0o755)
    buf += entry('dev/console', stat.S_IFCHR | 0o600, rmaj=5, rmin=1)
    buf += entry('dev/null', stat.S_IFCHR | 0o666, rmaj=1, rmin=3)
    buf += entry('dev/ttyS1', stat.S_IFCHR | 0o600, rmaj=4, rmin=65)
    for dp, dns, fns in os.walk(root):
        dns.sort(); fns.sort()
        rel = os.path.relpath(dp, root)
        if rel != '.':
            st = os.lstat(dp)
            buf += entry(rel, stat.S_IFDIR | (st.st_mode & 0o7777))
        for fn in fns:
            p = os.path.join(dp, fn)
            r = os.path.relpath(p, root)
            st = os.lstat(p)
            if stat.S_ISLNK(st.st_mode):
                buf += entry(r, stat.S_IFLNK | 0o777, os.readlink(p).encode())
            elif stat.S_ISREG(st.st_mode):
                buf += entry(r, stat.S_IFREG | (st.st_mode & 0o7777), open(p, 'rb').read())
            elif stat.S_ISDIR(st.st_mode):
                buf += entry(r, stat.S_IFDIR | (st.st_mode & 0o7777))
    buf += entry('TRAILER!!!', 0, nlink=1)
    buf += b'\0' * (-len(buf) % 512)
    with gzip.open(out, 'wb', compresslevel=1) as f:
        f.write(buf)
    print('initramfs: %d entries, %d bytes raw' % (INO - 1, len(buf)))

if __name__ == '__main__':
    pack(sys.argv[1], sys.argv[2])
