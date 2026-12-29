#!/usr/bin/env python3
# CPIO newc; pack device records only in the guest. Cache the immutable part.
import os,sys,stat
from pathlib import Path as P
W=P('_work')
root=W/'rootfs'
base=W/'base.newc'
ino=0
def add(name,mode,data=b'',major=0,minor=0):
    global ino
    ino+=1
    b=os.fsencode(name)+b'\0'
    f.write(b'070701'+(''.join('%08x'%v for v in [ino,mode,0,0,1,0,len(data),0,0,major,minor,len(b),0])).encode()+b)
    f.write(b'\0'*(-f.tell()%4))
    f.write(data)
    f.write(b'\0'*(-f.tell()%4))
def include(p):
    m=p.lstat().st_mode
    if stat.S_ISDIR(m):
        if p!=root: add(str(p.relative_to(root)),m)
        if p==root/'dev': return
        for child in sorted(p.iterdir()): include(child)
    elif stat.S_ISLNK(m): add(str(p.relative_to(root)),m,os.fsencode(os.readlink(p)))
    elif stat.S_ISREG(m): add(str(p.relative_to(root)),m,p.read_bytes())
    else: raise ValueError(str(p))
if not base.exists():
    with (W/'in-progress').open('wb') as f:
        include(root)
        add('dev/console',0o20600,b'',5,1)
        add('dev/null',0o20666,b'',1,3)
        add('lab',0o40755)
        for mod in sorted((W/'lib/modules').rglob('*.ko')):
            add('lab/'+mod.name,0o100644,mod.read_bytes())
    (W/'in-progress').rename(base)
ino=5000
with (W/'guest.cpio').open('wb') as f:
    f.write(base.read_bytes())
    for src in sys.argv[1:]:
        dst,p=src.split('=',1)
        add(dst,0o100755,P(p).read_bytes())
    add('TRAILER!!!',0)
    f.write(b'\0'*(-f.tell()%512))
print('Guest initrd bytes', (W/'guest.cpio').stat().st_size)
