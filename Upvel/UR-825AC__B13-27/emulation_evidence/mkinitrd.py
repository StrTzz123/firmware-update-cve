#!/usr/bin/env python3
"""Create a root-owned newc in memory. Never dereference a vendor symlink."""
import os,stat,gzip,hashlib,sys
from pathlib import Path
o=Path(__file__).resolve().parent
w=o.parent/'_work'
r=w/'rootfs'
k=Path.home()/'datasets/kernels/mipseb/modules'
image=bytearray()
ino=0
def align(n):
    image.extend(b'\0'*(-len(image)%n))
def add(name,mode,data=b'',dev=(0,0)):
    global ino
    ino+=1
    nm=os.fsencode(name)+b'\0'
    fields=(ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(data),0,0,*dev,len(nm),0)
    image.extend(('070701'+''.join('%08x'%i for i in fields)).encode()+nm)
    align(4)
    image.extend(data)
    align(4)
def walk(d):
    for p in sorted(d.iterdir()):
        name=p.relative_to(r).as_posix()
        mode=p.lstat().st_mode
        if stat.S_ISLNK(mode): add(name,mode,os.fsencode(os.readlink(p)))
        elif stat.S_ISDIR(mode):
            add(name,mode)
            walk(p)
        elif stat.S_ISREG(mode):
            data=p.read_bytes()
            if name=='etc/inittab':
                line=b'::sysinit:/etc/init.d/rcS\n'
                assert data.count(line)==1
                data=data.replace(line,line+b'::sysinit:/lab/after-rcS.sh\n')
                print('Guest inittab:\n'+data.decode())
            add(name,mode,data)
        else: raise ValueError(name)
walk(r)
for node,dev in [('console',(5,1)),('null',(1,3)),('ttyS0',(4,64))]:
    add('dev/'+node,stat.S_IFCHR|0o600,b'',dev)
add('lab',stat.S_IFDIR|0o755)
for p in (o/'pre-init.sh',o/'after-rcS.sh',w/'gueststat',k/'mii.ko',k/'pcnet32.ko'):
    data=p.read_bytes()
    print(p,hashlib.sha256(data).hexdigest())
    add('lab/'+p.name,stat.S_IFREG|0o755,data)
add('TRAILER!!!',0)
align(512)
data=gzip.compress(bytes(image),compresslevel=3,mtime=0)
(w/'malta.cpio.gz').write_bytes(data)
print('initramfs',len(data),hashlib.sha256(data).hexdigest())
