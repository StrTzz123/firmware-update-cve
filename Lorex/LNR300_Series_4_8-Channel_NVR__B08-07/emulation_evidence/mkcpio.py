#!/usr/bin/env python3
"""Build a newc initramfs from the staged Minix tree, without creating host devices."""
import os,sys,stat,struct
from pathlib import Path
r,mods,lab=map(Path,sys.argv[1:4])
out=sys.stdout.buffer
ino=0
def record(path,mode,data=b'',dev=(0,0)):
    global ino
    ino+=1
    name=os.fsencode(path)+b'\0'
    fields=[ino,mode,0,0,1,0,len(data),0,0,*dev,len(name),0]
    hdr=b'070701'+b''.join(('%08x'%v).encode() for v in fields)+name
    out.write(hdr+b'\0'*(-len(hdr)%4))
    out.write(data)
    out.write(b'\0'*(-len(data)%4))
def add(p,rel):
    st=p.lstat()
    if stat.S_ISDIR(st.st_mode):
        record(rel,stat.S_IFDIR|(0o1777 if rel=='tmp' else 0o755))
        if rel not in ('home/app','opt'):
            for q in sorted(p.iterdir()): add(q,rel+'/'+q.name)
    elif stat.S_ISLNK(st.st_mode):
        record(rel,stat.S_IFLNK|0o777,os.fsencode(os.readlink(p)))
    elif stat.S_ISREG(st.st_mode):
        data=p.read_bytes()
        if len(sys.argv)>4 and sys.argv[4] in ('trace','io-test'):
            if rel=='etc/init.d/rcS':
                data=b'exec >/dev/console 2>&1\nset -x\n'+data
            if rel=='home/hik/start.sh':
                data=data.replace(b'#!/bin/sh\n',b'#!/bin/sh\nset -x\n',1)
                for name in (b'iscsi/iscsid',b'pppoed',b'hicore',b'tunnelStart'):
                    old=b'./'+name+b'&'
                    assert data.count(old)==1
                    data=data.replace(old,b'( ./'+name+b'; echo "[lab] '+name+b' exit=$?" ) &')
            if sys.argv[4]=='io-test':
                if rel=='etc/S_udev':
                    assert data.count(b'/dev/hikio c 253 0')==1
                    data=data.replace(b'/dev/hikio c 253 0',b'/dev/hikio c 1 3')
                if rel=='home/hik/start.sh':
                    data=data.replace(b'( ./hicore;', b'( echo "[lab] diagnostic only: hikio is a null device"; ls -l /dev/hikio; ./hicore > /tmp/hicore.log 2>&1; result=$?; echo "[lab] hicore output begins"; cat /tmp/hicore.log; echo "[lab] hicore output ends";')
                    data=data.replace(b'[lab] hicore exit=$?',b'[lab] hicore exit=$result')
        record(rel,stat.S_IFREG|(st.st_mode&0o755),data)
    else: raise ValueError(rel)
for p in sorted(r.iterdir()): add(p,p.name)
for name,major,minor in [('console',5,1),('null',1,3),('ttyS0',4,64)]:
    record('dev/'+name,stat.S_IFCHR|0o666,dev=(major,minor))
add(lab,'lab')
for m in ('failover','net_failover','virtio_mmio','virtio_net','virtio-rng'):
    add(mods/(m+'.ko'),'lab/'+m+'.ko')
record('TRAILER!!!',0)
out.write(bytes(-out.tell()%512))
