#!/usr/bin/env python3
"""Package a read-only source tree into a newc archive, without host-side mknod or following symlinks."""
from pathlib import Path
import gzip, os, stat, sys

base = Path.home() / 'lab_runs/B06-16'
work = base / '_work'
root = work / 'rootfs'
out = Path(__file__).resolve().parent
mods = Path.home() / 'datasets/kernels/malta_419_modules'
ino = 0
def emit(name, mode, data=b'', mtime=0, dev=(0, 0)):
    global ino
    ino += 1
    n = os.fsencode(name) + b'\0'
    fields = (ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,*dev,len(n),0)
    header = b'070701' + b''.join(b'%08x'%x for x in fields) + n
    f.write(header + b'\0'*(-len(header)%4))
    f.write(data + b'\0'*(-len(data)%4))

def walk(src):
    for p in sorted(src.iterdir()):
        s = p.lstat()
        mode = s.st_mode
        rel = p.relative_to(root).as_posix()
        if stat.S_ISDIR(mode):
            emit(rel,mode,mtime=int(s.st_mtime))
            walk(p)
        elif stat.S_ISREG(mode):
            emit(rel,mode,p.read_bytes(),int(s.st_mtime))
        elif stat.S_ISLNK(mode):
            emit(rel,mode,os.fsencode(os.readlink(p)),int(s.st_mtime))
        else:
            raise ValueError(rel)

with gzip.GzipFile(str(work/'vendor.cpio.gz'), 'wb', compresslevel=3, mtime=0) as f:
    walk(root)
    print('rootfs entries excluding .:',ino)
    assert ino == 2179
    for name,major,minor in [('console',5,1),('null',1,3),('ttyS0',4,64),('ttyS1',4,65)]:
        emit('dev/'+name,stat.S_IFCHR | 0o600,dev=(major,minor))
    emit('lab',stat.S_IFDIR | 0o755)
    for name in ('mii.ko','pcnet32.ko'):
        emit('lab/'+name,stat.S_IFREG | 0o644,(mods/name).read_bytes())
    for name in ('start','observe'):
        emit('lab/'+name,stat.S_IFREG | 0o755,(out/('guest-'+name+'.sh')).read_bytes())
    emit('TRAILER!!!',0)
    f.write(b'\0'*(-f.tell()%512))
print('archive bytes:', (work/'vendor.cpio.gz').stat().st_size)
