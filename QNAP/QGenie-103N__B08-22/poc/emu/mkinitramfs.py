#!/usr/bin/env python3
"""Pack the vendor rootfs + /lab + /init into a newc initramfs (gzip).  Symlinks are stored as symlinks, the four
device nodes the kernel/init need are written with major:minor (no privileged mknod needed).

usage: mkinitramfs.py <rootfs> <lab_dir> <init_file> <out.cpio.gz> <manifest.txt>
"""
import gzip, itertools, os, stat, sys
from pathlib import Path

root, lab, initf, outf, manf = sys.argv[1:6]
root, lab = Path(root), Path(lab)
buf = bytearray()
inos = itertools.count(1)
count = 0


def pad():
    buf.extend(bytes(-len(buf) % 4))


def add(name, mode=0, data=b"", rdev=(0, 0), nlink=1):
    global count
    nm = os.fsencode(name) + b"\0"
    vals = [next(inos), mode, 0, 0, nlink, 0, len(data), 0, 0, *rdev, len(nm), 0]
    buf.extend(b"070701" + "".join("%08x" % (x & 0xFFFFFFFF) for x in vals).encode() + nm)
    pad()
    buf.extend(data)
    pad()
    count += 1


def walk(base, prefix):
    for p in sorted(base.rglob("*")):
        name = prefix + p.relative_to(base).as_posix()
        st = p.lstat()
        if stat.S_ISREG(st.st_mode):
            data = p.read_bytes()
        elif stat.S_ISLNK(st.st_mode):
            data = os.fsencode(os.readlink(p))
        else:
            assert stat.S_ISDIR(st.st_mode), name
            data = b""
        add(name, st.st_mode, data, nlink=(2 if stat.S_ISDIR(st.st_mode) else 1))


walk(root, "")
for name, mode, dev in [("console", 0o600, (5, 1)), ("null", 0o666, (1, 3)), ("ttyS0", 0o600, (4, 64)), ("ttyS1", 0o600, (4, 65))]:
    if not os.path.lexists(root / "dev" / name):
        add("dev/" + name, stat.S_IFCHR | mode, rdev=dev)
add("lab", stat.S_IFDIR | 0o755)
walk(lab, "lab/")
add("init", stat.S_IFREG | 0o755, Path(initf).read_bytes())
add("TRAILER!!!")
buf.extend(bytes(-len(buf) % 512))
Path(outf).write_bytes(gzip.compress(bytes(buf), compresslevel=5, mtime=0))
Path(manf).write_text("entries %d, newc bytes %d, gzip bytes %d\n" % (count, len(buf), os.path.getsize(outf)))
