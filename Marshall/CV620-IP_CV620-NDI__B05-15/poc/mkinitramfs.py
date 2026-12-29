#!/usr/bin/env python3
"""mkinitramfs.py - pack the vendor rootfs plus a lab directory into a newc cpio archive
(written to stdout) without needing root: device nodes are emitted as newc entries.

usage: mkinitramfs.py <rootfs> <lab-dir>
The lab files appear as /lab/<name> in the guest (mode 0755).
"""
import os, stat, sys, itertools

root, lab = sys.argv[1], sys.argv[2]
out = sys.stdout.buffer
counter = itertools.count(1)


def entry(name, mode, data=b'', major=0, minor=0, mtime=0):
    fname = os.fsencode(name) + b'\0'
    fields = (next(counter), mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime,
              len(data), 0, 1, major, minor, len(fname), 0)
    head = b'070701' + b''.join(b'%08x' % v for v in fields) + fname
    out.write(head + b'\0' * (-len(head) % 4))
    out.write(data + b'\0' * (-len(data) % 4))


def tree(d):
    for f in sorted(os.scandir(d), key=lambda e: e.name):
        s = f.stat(follow_symlinks=False)
        m = s.st_mode
        if stat.S_ISLNK(m):
            data = os.fsencode(os.readlink(f.path))
        elif stat.S_ISREG(m):
            data = open(f.path, 'rb').read()
        elif stat.S_ISDIR(m) or stat.S_ISFIFO(m):
            data = b''
        else:
            raise ValueError(f.path)
        entry(os.path.relpath(f.path, root), m, data)
        if stat.S_ISDIR(m):
            tree(f.path)


tree(root)
entry('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
entry('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
entry('lab', stat.S_IFDIR | 0o755)
for f in sorted(os.listdir(lab)):
    entry('lab/' + f, stat.S_IFREG | 0o755, open(os.path.join(lab, f), 'rb').read())
entry('TRAILER!!!', 0)
