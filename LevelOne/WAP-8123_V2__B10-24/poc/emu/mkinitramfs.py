"""Pack the extracted vendor tree into a newc initramfs (adapted from the Codex B10-24 record).

usage: mkinitramfs.py <work_dir(with rootfs/)> <lab_overlay_dir> <output.cpio.gz> <kernel_dir>
Guest symlinks stay symlinks, no device nodes are created on the host (dev/console and
dev/null are declared directly in the archive).
"""
import gzip
import os
import stat
import sys
from pathlib import Path

work = Path(sys.argv[1])
root = work / 'rootfs'
lab = Path(sys.argv[2])
output = Path(sys.argv[3])
kern = Path(sys.argv[4])
ino = 0
f = None


def record(name, mode, data=b'', major=0, minor=0, mtime=0):
    global ino
    ino += 1
    path = os.fsencode(name) + b'\0'
    fields = (ino, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 0,
              major, minor, len(path), 0)
    header = b'070701' + ''.join('%08x' % n for n in fields).encode() + path
    f.write(header + b'\0' * (-len(header) % 4))
    f.write(data + b'\0' * (-len(data) % 4))


def addtree(directory, prefix=''):
    for item in sorted(directory.iterdir()):
        st = item.lstat()
        name = prefix + item.name
        if name == 'dev/console':
            continue
        mode = st.st_mode
        if stat.S_ISDIR(mode):
            record(name, mode, mtime=int(st.st_mtime))
            addtree(item, name + '/')
        elif stat.S_ISREG(mode):
            record(name, mode, item.read_bytes(), mtime=int(st.st_mtime))
        elif stat.S_ISLNK(mode):
            record(name, mode, os.fsencode(os.readlink(item)), mtime=int(st.st_mtime))
        else:
            raise ValueError(name)


with gzip.open(output, 'wb', compresslevel=2) as f:
    addtree(root)
    record('dev/console', stat.S_IFCHR | 0o600, b'', 5, 1)
    record('dev/null', stat.S_IFCHR | 0o666, b'', 1, 3)
    record('lab', stat.S_IFDIR | 0o755)
    record('lab/ttyS1', stat.S_IFCHR | 0o600, b'', 4, 65)
    addtree(lab, 'lab/')
    for name in ('mii.ko', 'pcnet32.ko'):
        record('lab/' + name, stat.S_IFREG | 0o644, (kern / 'modules' / name).read_bytes())
    record('TRAILER!!!', 0)
    f.write(b'\0' * (-f.tell() % 512))
print('initramfs', ino, 'entries', output.stat().st_size, 'bytes', output)
