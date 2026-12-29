#!/usr/bin/env python3
"""Create a root-owned newc initramfs, including /dev/console, without sudo."""
import gzip,os,stat,sys,pathlib
P=pathlib.Path
w=P('_work')
k=P.home()/'datasets/kernels/arm_virt'
seen=set()
def put(name,mode,buf=b'',major=0,minor=0):
    if name in seen: raise ValueError(name)
    seen.add(name)
    path=os.fsencode(name)+b'\0'
    fields=[len(seen),mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(buf),0,0,major,minor,len(path),0]
    h=b'070701'+b''.join(b'%08x'%i for i in fields)+path
    out.write(h+b'\0'*(-len(h)%4))
    out.write(buf+b'\0'*(-len(buf)%4))
def directory(n):put(n,stat.S_IFDIR|0o755)
def binary(n,p):put(n,stat.S_IFREG|0o755,p.read_bytes())
def link(n,t):put(n,stat.S_IFLNK|0o777,os.fsencode(t))
def tree(p,dest):
    for f in sorted(p.iterdir()):
        n=dest+'/'+f.name
        if n in ['dnake/bin/.ssh','dnake/bin/cert','dnake/bin/dropbear','dnake/bin/scp']:continue
        mode=f.lstat().st_mode
        if stat.S_ISLNK(mode):link(n,os.readlink(f))
        elif stat.S_ISDIR(mode):directory(n);tree(f,n)
        elif stat.S_ISREG(mode):put(n,mode,f.read_bytes())
        else:raise ValueError(f)
with gzip.GzipFile(str(w/'guest.cpio.gz'),'wb',compresslevel=2,mtime=0) as out:
    for d in 'bin sbin usr usr/bin usr/sbin proc sys dev run tmp etc var root data lib modules opt dnake system system/bin system/lib'.split():directory(d)
    put('dev/console',stat.S_IFCHR|0o600,b'',5,1)
    put('dev/null',stat.S_IFCHR|0o666,b'',1,3)
    binary('bin/busybox',w/'deb/bin/busybox')
    link('bin/sh','busybox')
    binary('init',P('out/guest-init.sh'))
    for m in ['virtio_mmio','failover','net_failover','virtio_net','virtio-rng']:
        binary('modules/'+m+'.ko',k/('modules/'+m+'.ko'))
    put('etc/passwd',stat.S_IFREG|0o644,b'root:x:0:0:root:/root:/bin/sh\nnobody:x:65534:65534:nobody:/:/bin/false\n')
    put('etc/group',stat.S_IFREG|0o644,b'root:x:0:\nnogroup:x:65534:\n')
    put('etc/hosts',stat.S_IFREG|0o644,b'127.0.0.1 localhost\n10.0.2.15 panel\n')
    binary('bin/strace',w/'strace/usr/bin/strace')
    for m in ['ld-linux-armhf.so.3','libc.so.6']:
        binary('lib/'+m,w/'gnu/lib/arm-linux-gnueabihf'/m)
    import struct
    put('opt/empty-properties',stat.S_IFREG|0o444,struct.pack('<4I',20,0,0x504f5250,0xfc6ed0ab).ljust(131072,b'\0'))
    tree(w/'rootfs','dnake')
    if (w/'bionic').exists():
        directory('opt/android')
        tree(w/'bionic','opt/android')
    put('TRAILER!!!',0)
print('newc entries including trailer:',len(seen))
