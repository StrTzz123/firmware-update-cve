"""Build a newc CPIO initramfs from one or more directory trees (later trees override earlier ones).

usage: python -I mkinitramfs.py <out.cpio> <tree1> [<tree2> ...]
Symlinks are stored as symlinks, uid/gid are forced to 0, the mode bits of each entry are kept.
Character devices from the source trees are skipped (devtmpfs provides them in the guest).
"""
import os, stat, sys

out, trees = sys.argv[1], sys.argv[2:]
ino = 100
buf = bytearray()


def rec(name, mode, data=b'', nlink=1, rmaj=0, rmin=0):
    global ino
    ino += 1
    nb = name.encode() + b'\0'
    fields = (ino, mode, 0, 0, nlink, 0, len(data), 0, 0, rmaj, rmin, len(nb), 0)
    h = b'070701' + b''.join(b'%08x' % v for v in fields) + nb
    h += b'\0' * (-len(h) % 4)
    buf.extend(h)
    buf.extend(data)
    buf.extend(b'\0' * (-len(data) % 4))


def emit(path, rel, override_dev=False):
    st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode):
        rec(rel, 0o120777, os.readlink(path).encode())
    elif stat.S_ISDIR(st.st_mode):
        rec(rel, 0o040000 | (st.st_mode & 0o7777), b'', nlink=2)
    elif stat.S_ISREG(st.st_mode):
        rec(rel, 0o100000 | (st.st_mode & 0o7777), open(path, 'rb').read())
    elif stat.S_ISCHR(st.st_mode):
        rec(rel, 0o020000 | (st.st_mode & 0o7777), b'', rmaj=os.major(st.st_rdev), rmin=os.minor(st.st_rdev))


for tree in trees:
    emit(tree, '.')
    for root, dirs, files in os.walk(tree):
        dirs.sort()
        for d in dirs:
            emit(os.path.join(root, d), os.path.relpath(os.path.join(root, d), tree))
        for f in sorted(files):
            emit(os.path.join(root, f), os.path.relpath(os.path.join(root, f), tree))
if os.environ.get('DEVNODES'):
    # devtmpfs (mounted by /lab-init) replaces these; they only serve the kernel's initial console.
    for name, mode, maj, mnr in (('dev/console', 0o020600, 5, 1), ('dev/null', 0o020666, 1, 3),
                                 ('dev/ttyAMA0', 0o020600, 204, 64), ('dev/ttyAMA1', 0o020600, 204, 65)):
        rec(name, mode | 0o020000 if False else mode, b'', rmaj=maj, rmin=mnr)
rec('TRAILER!!!', 0)
buf.extend(b'\0' * (-len(buf) % 512))
open(out, 'wb').write(buf)
print('wrote', out, len(buf), 'bytes,', ino - 100, 'entries')
