"""Build a newc initramfs from the pristine vendor rootfs + lab files (B15-24 PoC).
Vendor files are byte-identical except etc/inittab, which gets one extra sysinit entry
that starts the lab driver before the vendor rcS (and one after it, to mark completion)."""
import gzip, os, stat, sys
from pathlib import Path
w = Path(sys.argv[1])            # _work
out_path = Path(sys.argv[2])     # output cpio.gz
r = w / 'rootfs'
modules = Path.home() / 'datasets/kernels/malta_419_modules'
ino = 0
out = gzip.GzipFile(str(out_path), 'wb', compresslevel=1, mtime=0)
def put(name, mode=0o100755, data=b'', dev=(0, 0)):
    global ino
    ino += 1
    nm = os.fsencode(name) + b'\0'
    header = b'070701' + b''.join(f'{i:08x}'.encode() for i in
        (ino, mode, 0, 0, 1, 0, len(data), 0, 0, *dev, len(nm), 0))
    for x in (header + nm, data):
        out.write(x); out.write(b'\0' * (-len(x) % 4))
for parent, dirs, files in os.walk(r, followlinks=False):
    dirs.sort()
    for name in dirs + sorted(files):
        p = Path(parent) / name
        rel = str(p.relative_to(r))
        m = p.lstat().st_mode
        if stat.S_ISREG(m): data = p.read_bytes()
        elif stat.S_ISLNK(m): data = os.fsencode(os.readlink(p))
        elif stat.S_ISDIR(m): data = b''
        else: raise ValueError(rel)
        if rel == 'etc/inittab':
            assert data == b'::sysinit:/etc_ro/rcS\n', data
            data = b'::sysinit:/lab/begin\n' + data + b'::sysinit:/lab/finished\n'
        put(rel, m, data)
for name, dev in {'console': (5, 1), 'null': (1, 3), 'ttyS0': (4, 64), 'ttyS1': (4, 65), 'zero': (1, 5),
                  'urandom': (1, 9), 'random': (1, 8), 'tty': (5, 0), 'ptmx': (5, 2)}.items():
    put('dev/' + name, 0o020600, dev=dev)
put('lab', 0o040755)
put('proc', 0o040555); put('sys', 0o040555); put('tmp', 0o041777); put('var/run', 0o040755)
put('lib/modules/4.19.0-21-4kc-malta', 0o040755)
for name in ('mii.ko', 'pcnet32.ko'):
    put('lib/modules/4.19.0-21-4kc-malta/' + name, 0o100644, (modules / name).read_bytes())
put('lab/begin', data=(w / 'emu/begin.sh').read_bytes())
put('lab/poc.sh', data=(w / 'emu/poc.sh').read_bytes())
put('lab/devmgr_shim.so', 0o100755, (w / 'emu/devmgr_shim.so').read_bytes())
put('lab/finished', data=b'#!/bin/sh\necho "[LAB] sysinit returned"\ntouch /lab/done\n')
put('TRAILER!!!', 0)
out.close()
print(out_path, os.path.getsize(out_path), 'bytes')
