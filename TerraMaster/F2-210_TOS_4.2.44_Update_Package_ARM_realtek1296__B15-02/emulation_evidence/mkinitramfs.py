#!/usr/bin/env python3
"""Construct a newc ramdisk without host mounts, device nodes or chroot."""
from pathlib import Path, PurePosixPath
import tarfile, stat, itertools, os
B = Path(__file__).resolve().parent.parent
W, O = B/'_work', B/'out'
out = (W/'tos.cpio').open('wb')
counter = itertools.count(1)
def entry(path, mode, data=b'', uid=0, gid=0, mtime=0, rdev=(0,0)):
    name = os.fsencode(path)+b'\x00'
    fields = [next(counter),mode,uid,gid,1,int(mtime),len(data),0,0,*rdev,len(name),0]
    out.write(b'070701'+b''.join(('%08x'%n).encode() for n in fields)+name)
    out.write(b'\x00'*(-out.tell()%4))
    out.write(data)
    out.write(b'\x00'*(-out.tell()%4))
def addtar(filename,prefix=''):
    with tarfile.open(filename,mode='r|*') as t:
        for info in t:
            name = PurePosixPath(info.name)
            assert not name.is_absolute() and '..' not in name.parts
            if not name.parts:
                continue
            path = prefix+str(name)
            if info.isdir():
                typ,data=stat.S_IFDIR,b''
            elif info.issym():
                typ,data=stat.S_IFLNK,os.fsencode(info.linkname)
            elif info.isfile():
                typ,data=stat.S_IFREG,t.extractfile(info).read()
            else:
                raise RuntimeError(info.name)
            entry(path,typ | info.mode,data,info.uid,info.gid,info.mtime)
    print('included',filename,'as /'+prefix)
addtar(W/'sample.tar')
addtar(W/'rootfs/usr/@appweb/www.bz2','usr/www/')
for d in ('dev','proc','sys','run','lab','rom','overlay'):
    entry(d,stat.S_IFDIR|0o755)
entry('dev/console',stat.S_IFCHR|0o600,rdev=(5,1))
entry('dev/null',stat.S_IFCHR|0o666,rdev=(1,3))
for name in ['virtio_mmio','failover','net_failover','virtio_net']:
    p,=(W/'di/lib/modules').rglob(name+'.ko')
    entry('lab/'+p.name,stat.S_IFREG|0o644,p.read_bytes())
    print('module',p)
entry('init',stat.S_IFREG|0o755,(O/'guest-init.sh').read_bytes())
entry('lab/observe',stat.S_IFREG|0o755,(O/'observe.sh').read_bytes())
entry('TRAILER!!!',0)
out.write(b'\x00'*(-out.tell()%512))
print('newc bytes',out.tell())
out.close()
