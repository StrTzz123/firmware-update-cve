#!/usr/bin/env python3
"""B06-16: pack the extracted vendor rootfs into a newc initramfs for qemu-system-mipsel/Malta.

Same archive layout as the Codex boot recipe (original modes and symlinks, no host-side mknod).
Vendor files are copied byte for byte, with ONE documented lab hook:
the password hash of the uid-0 account 'admin' in etc/shadow is replaced by a known MD5-crypt
value so that the LuCI login can be exercised. Nothing else is changed.
usage: pack.py <rootfs> <vendor.cpio.gz> <modules_dir> <lab_dir> <lab_md5crypt_hash>
"""
import gzip, os, stat, sys
from pathlib import Path

root, dest, mods, lab, labhash = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]), sys.argv[5]
ino = 0
hooks = []


def emit(name, mode, data=b'', mtime=0, dev=(0, 0)):
    global ino
    ino += 1
    n = os.fsencode(name) + b'\0'
    fields = (ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 0, *dev, len(n), 0)
    header = b'070701' + b''.join(b'%08x' % x for x in fields) + n
    f.write(header + b'\0' * (-len(header) % 4))
    f.write(data + b'\0' * (-len(data) % 4))


def walk(src):
    for p in sorted(src.iterdir()):
        s = p.lstat()
        mode = s.st_mode
        rel = p.relative_to(root).as_posix()
        if stat.S_ISDIR(mode):
            emit(rel, mode, mtime=int(s.st_mtime))
            walk(p)
        elif stat.S_ISREG(mode):
            data = p.read_bytes()
            if rel == 'etc/shadow' and labhash != 'none':
                lines = data.split(b'\n')
                for i, line in enumerate(lines):
                    if line.startswith(b'admin:'):
                        old = line.split(b':')[1]
                        lines[i] = b'admin:' + labhash.encode() + line[len(b'admin:') + len(old):]
                        hooks.append('etc/shadow admin hash: %s -> %s (lab hook)' % (old.decode(), labhash))
                data = b'\n'.join(lines)
            emit(rel, mode, data, int(s.st_mtime))
        elif stat.S_ISLNK(mode):
            emit(rel, mode, os.fsencode(os.readlink(p)), int(s.st_mtime))
        else:
            raise ValueError(rel)


with gzip.GzipFile(str(dest), 'wb', compresslevel=3, mtime=0) as f:
    walk(root)
    print('vendor rootfs entries excluding .:', ino)
    for name, major, minor in [('console', 5, 1), ('null', 1, 3), ('ttyS0', 4, 64), ('ttyS1', 4, 65)]:
        emit('dev/' + name, stat.S_IFCHR | 0o600, dev=(major, minor))
    emit('lab', stat.S_IFDIR | 0o755)
    for name in ('mii.ko', 'pcnet32.ko'):
        emit('lab/' + name, stat.S_IFREG | 0o644, (mods / name).read_bytes())
    for name in ('start', 'observe'):
        emit('lab/' + name, stat.S_IFREG | 0o755, (lab / ('guest-%s.sh' % name)).read_bytes())
    emit('TRAILER!!!', 0)
    f.write(b'\0' * (-f.tell() % 512))
print('\n'.join(hooks) if hooks else 'no hook: etc/shadow is the pristine vendor file')
print('archive bytes:', dest.stat().st_size)
