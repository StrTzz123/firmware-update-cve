#!/usr/bin/env python3
"""Create a newc initramfs. Never follow links from the extracted root."""
import os, sys, stat, pathlib, gzip, shutil, re
from pathlib import Path
w, o, k = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
root = w/'rootfs'
modroot=w/'deb/lib/modules'/k/'kernel'
modules={p.stem.replace('-','_'):p for p in modroot.rglob('*.ko')}
ordered={}
def visit(name):
    if name in ordered: return
    p=modules[name]
    for dep in re.search(rb'\x00depends=([^\x00]*)',p.read_bytes())[1].decode().split(','):
        if dep: visit(dep)
    ordered[name]=p
for name in 'virtio_mmio virtio_console virtio_net virtio_rng bridge 8021q tun'.split():
    visit(name)
number=0
def entry(name,mode,data=b'',major=0,minor=0,mtime=0):
    global number
    number+=1
    name=os.fsencode(name)+b'\0'
    vals=[number,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(name),0]
    z.write(b'070701'+b''.join(b'%08x'%v for v in vals)+name)
    z.write(b'\0'*((-(110+len(name)))%4))
    z.write(data)
    z.write(b'\0'*((-len(data))%4))
def tree(path,prefix,skip=()):
    for p in sorted(path.iterdir()):
        target=prefix+p.name
        if target in skip: continue
        st=p.lstat()
        mode=st.st_mode
        data=b''
        if stat.S_ISLNK(mode): data=os.fsencode(os.readlink(p))
        elif stat.S_ISREG(mode): data=p.read_bytes()
        elif not stat.S_ISDIR(mode): raise ValueError(p)
        entry(target,mode,data,mtime=int(st.st_mtime))
        if stat.S_ISDIR(mode): tree(p,target+'/',skip)
with gzip.open(w/'initrd.gz','wb',compresslevel=1) as z:
    tree(root,'')
    entry('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
    entry('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
    tree(root,'rom/',('rom/rom',))
    entry('lib/firmware/IPQ6018',stat.S_IFDIR|0o755)
    entry('lib/firmware/IPQ6018/WIFI_FW',stat.S_IFDIR|0o755)
    tree(w/'wifi_fw','lib/firmware/IPQ6018/WIFI_FW/')
    entry('lab',stat.S_IFDIR|0o755)
    entry('lab/busybox',stat.S_IFREG|0o755,(w/'bb/bin/busybox').read_bytes())
    for script in ('early.sh','watch.sh'):
        entry('lab/'+script,stat.S_IFREG|0o755,(o/script).read_bytes())
    entry('lab/modules',stat.S_IFREG|0o644,(''.join('/lab/'+p.name+'\n' for p in ordered.values())).encode())
    for p in ordered.values():
        print(p.relative_to(modroot))
        entry('lab/'+p.name,stat.S_IFREG|0o644,p.read_bytes())
    entry('TRAILER!!!',0)
print('packed',number,'newc records, bytes', (w/'initrd.gz').stat().st_size)
