"""Pack the extracted tree without following symlinks. All IDs in the image are 0/0."""
from pathlib import Path
import os, sys, stat, hashlib
W=Path('_work')
R=W/'rootfs'
O=Path(__file__).resolve().parent
mode=sys.argv[1]
ino=0
def add(path,mode,data=b'',major=0,minor=0,mtime=0):
    global ino
    ino+=1
    name=os.fsencode(path)+b'\0'
    nums=[ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(name),0]
    f.write(b'070701'+(''.join('%08x'%n for n in nums)).encode()+name)
    f.write(b'\0'*(-f.tell()%4))
    f.write(data)
    f.write(b'\0'*(-f.tell()%4))
def tree(p):
    for item in sorted(p.iterdir()):
        rel=str(item.relative_to(R))
        s=item.lstat()
        if stat.S_ISLNK(s.st_mode): data=os.fsencode(os.readlink(item))
        elif stat.S_ISDIR(s.st_mode): data=b''
        elif stat.S_ISREG(s.st_mode): data=item.read_bytes()
        else: raise ValueError(rel)
        add(rel,s.st_mode,data,mtime=int(s.st_mtime))
        if stat.S_ISDIR(s.st_mode): tree(item)
with (W/(mode+'.cpio')).open('wb') as f:
    tree(R)
    assert ino==2747,ino
    add('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
    print('original nodes excluding /',ino)
    if mode!='stock':
        add('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
        add('lib/modules/6.1.0-50-arm64',stat.S_IFDIR|0o755)
        add('lab',stat.S_IFDIR|0o755)
        for p in ['init','observe']:
            add('lab/'+p,stat.S_IFREG|0o755,(O/('guest-'+p+'.sh')).read_bytes())
        for mod in 'virtio_mmio virtio_console virtio-rng failover net_failover virtio_net llc stp bridge'.split():
            p,=(W/'di/lib/modules').rglob(mod+'.ko')
            print(p)
            add('lib/modules/6.1.0-50-arm64/'+p.name,stat.S_IFREG|0o644,p.read_bytes())
    add('TRAILER!!!',0)
    f.write(b'\0'*(-f.tell()%512))
    print(mode,f.tell(),'bytes')
