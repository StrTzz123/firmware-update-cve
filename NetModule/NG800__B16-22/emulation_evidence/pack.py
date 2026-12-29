"""Build newc initramfs from the firmware tar, preserving guest ownership and modes."""
import os, stat, gzip, tarfile, itertools, sys
from pathlib import Path
w=Path(os.environ['W'])
o=Path(os.environ['O'])
k=Path.home()/'datasets/kernels/arm_virt/modules'
ids=itertools.count(1)
def entry(name,mode,data=b'',uid=0,gid=0,mtime=0,dev=(0,0)):
    b=os.fsencode(name)+b'\0'
    fields=[next(ids),mode,uid,gid,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,*dev,len(b),0]
    header=b'070701'+b''.join(b'%08x'%i for i in fields)+b
    dest.write(header+b'\0'*(-len(header)%4))
    dest.write(data+b'\0'*(-len(data)%4))
with gzip.open(w/'boot.cpio.gz','wb',compresslevel=1) as dest:
    with tarfile.open(w/'payload-1000','r:') as arc:
        for item in arc:
            name=item.name.removeprefix('./')
            if name in {'','.'}: continue
            assert not name.startswith('/') and '..' not in name.split('/')
            if item.issym(): mode,data=stat.S_IFLNK,os.fsencode(item.linkname)
            elif item.isdir(): mode,data=stat.S_IFDIR,b''
            elif item.isfile(): mode,data=stat.S_IFREG,arc.extractfile(item).read()
            else: raise ValueError(name)
            entry(name,mode|item.mode,data,item.uid,item.gid,int(item.mtime))
    entry('dev/console',stat.S_IFCHR|0o600,dev=(5,1))
    entry('dev/null',stat.S_IFCHR|0o666,dev=(1,3))
    entry('lab',stat.S_IFDIR|0o755)
    for mod in ['virtio_mmio','failover','net_failover','virtio_net','virtio_console','virtio-rng']:
        entry('lab/'+mod+'.ko',stat.S_IFREG|0o644,(k/(mod+'.ko')).read_bytes())
    entry('init',stat.S_IFREG|0o755,(o/('guest-preinit.sh' if '--preinit' in sys.argv else 'guest-init.sh')).read_bytes())
    entry('lab/observe',stat.S_IFREG|0o755,(o/'observe.sh').read_bytes())
    entry('TRAILER!!!',0)
    dest.write(b'\0'*(-dest.tell()%512))
print('cpio.gz bytes:',(w/'boot.cpio.gz').stat().st_size)
