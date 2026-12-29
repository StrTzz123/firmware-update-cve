#!/usr/bin/env python3
"""B03-30 Level-1: pack a newc initramfs = vendor rootfs + <app tree> as /app + /lab files.

  l1_build.py <rootfs> <app_tree> <cpio_out> <lab_dir> <modules_dir> [extra file under /lab ...]

Every entry is owned by uid/gid 0 (the device runs everything as root).
"""
import os, stat, struct, itertools, sys
from pathlib import Path

rootfs, app, out, lab, mods = map(Path, sys.argv[1:6])
extra = sys.argv[6:]
serial = itertools.count(1)
devnodes = {'console': (5, 1), 'null': (1, 3), 'ttyS1': (4, 65)}
count = 0


def put(f, name, mode, body=b'', major=0, minor=0):
    global count
    name = os.fsencode(name) + b'\0'
    fields = (next(serial), mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, 0, len(body), 0, 0, major, minor, len(name), 0)
    f.write(b'070701' + b''.join(b'%08x' % n for n in fields) + name)
    f.write(bytes(-f.tell() % 4)); f.write(body); f.write(bytes(-f.tell() % 4))
    count += 1


def tree(base, prefix):
    for p in sorted(base.rglob('*')):
        name = prefix + p.relative_to(base).as_posix()
        if name in ('dev/console',) or name in devnodes:
            continue
        mode = p.lstat().st_mode
        if stat.S_ISREG(mode): b = p.read_bytes()
        elif stat.S_ISLNK(mode): b = os.fsencode(os.readlink(p))
        elif stat.S_ISDIR(mode): b = b''
        else: raise ValueError(name)
        yield name, mode, b


with open(out, 'wb') as f:
    for name, mode, b in tree(rootfs, ''):
        put(f, name, mode, b)
    put(f, 'app', stat.S_IFDIR | 0o755)
    for name, mode, b in tree(app, 'app/'):
        put(f, name, mode, b)
    for name, (a, bb) in devnodes.items():
        put(f, 'dev/' + name, stat.S_IFCHR | 0o600, b'', a, bb)
    put(f, 'lab', stat.S_IFDIR | 0o755)
    for name in ('mii.ko', 'pcnet32.ko'):
        put(f, 'lab/' + name, stat.S_IFREG | 0o644, (mods / name).read_bytes())
    for p in sorted(Path(lab).iterdir()):
        if p.name == 'start' and os.environ.get('LAB_START'):     # per-run generated start script
            put(f, 'lab/start', stat.S_IFREG | 0o755, open(os.environ['LAB_START'], 'rb').read())
        else:
            put(f, 'lab/' + p.name, stat.S_IFREG | 0o755, p.read_bytes())
    for x in extra:
        x = Path(x)
        put(f, 'lab/' + x.name, stat.S_IFREG | 0o644, x.read_bytes())
    put(f, 'TRAILER!!!', 0)
    f.write(bytes(-f.tell() % 512))
    print('cpio %s: %d entries, %d bytes' % (out, count, f.tell()))
