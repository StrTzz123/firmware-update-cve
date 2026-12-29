#!/usr/bin/env python3
"""Pack the vendor rootfs + lab files into a root-owned newc initramfs (never dereference vendor symlinks).
The ONLY change inside the vendor tree is one extra line in /etc/inittab (::sysinit:/lab/poc.sh after rcS).
usage: python3 -I mkinitrd.py <rootfs> <lab_src_dir> <out.cpio.gz> <lab_file>...   (the lab file poc*.sh becomes the sysinit hook)"""
import os,stat,gzip,hashlib,sys
from pathlib import Path
r=Path(sys.argv[1]); lab=Path(sys.argv[2]); out=Path(sys.argv[3]); files=sys.argv[4:]
image=bytearray(); ino=0
def align(n): image.extend(b'\0'*(-len(image)%n))
def add(name,mode,data=b'',dev=(0,0)):
    global ino
    ino+=1; nm=os.fsencode(name)+b'\0'
    fields=(ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(data),0,0,*dev,len(nm),0)
    image.extend(('070701'+''.join('%08x'%i for i in fields)).encode()+nm); align(4); image.extend(data); align(4)
def walk(d):
    for p in sorted(d.iterdir()):
        name=p.relative_to(r).as_posix(); mode=p.lstat().st_mode
        if stat.S_ISLNK(mode): add(name,mode,os.fsencode(os.readlink(p)))
        elif stat.S_ISDIR(mode): add(name,mode); walk(p)
        elif stat.S_ISREG(mode):
            data=p.read_bytes()
            if name=='etc/inittab':
                line=b'::sysinit:/etc/init.d/rcS\n'; assert data.count(line)==1
                poc=[Path(f).name for f in files if Path(f).name.startswith('poc') and Path(f).name.endswith('.sh')]; assert len(poc)==1
                data=data.replace(line,line+('::sysinit:/lab/%s\n'%poc[0]).encode())
                print('Guest inittab:\n'+data.decode())
            add(name,mode,data)
        else: raise ValueError(name)
walk(r)
for node,dev in [('console',(5,1)),('null',(1,3)),('ttyS0',(4,64))]: add('dev/'+node,stat.S_IFCHR|0o600,b'',dev)
add('lab',stat.S_IFDIR|0o755)
for f in files:
    p=Path(f); data=p.read_bytes()
    print(p.name,len(data),hashlib.sha256(data).hexdigest())
    add('lab/'+p.name,stat.S_IFREG|0o755,data)
add('TRAILER!!!',0); align(512)
data=gzip.compress(bytes(image),compresslevel=3,mtime=0)
out.write_bytes(data); print('initramfs',len(data),hashlib.sha256(data).hexdigest())
