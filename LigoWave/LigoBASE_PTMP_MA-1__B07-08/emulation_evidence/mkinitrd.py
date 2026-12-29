"""Pack extracted ARM userland without following its absolute symlinks."""
import gzip, os, stat, sys
from pathlib import Path
root, mods, output, extra = map(Path, sys.argv[1:])
ino=0
def pad(n): return b'\0'*(-n%4)
def entry(name,mode=0,data=b'',major=0,minor=0):
    global ino
    ino+=1
    s=os.fsencode(name)+b'\0'
    head=b'070701'+(''.join('%08x'%i for i in
         [ino,mode,0,0,1,0,len(data),0,0,major,minor,len(s),0])).encode()
    fp.write(head+s+pad(len(head)+len(s))+data+pad(len(data)))
def pack_tree(folder, prefix=''):
    for p in sorted(folder.rglob('*')):
        name=prefix+p.relative_to(folder).as_posix()
        mode=p.lstat().st_mode
        if stat.S_ISDIR(mode): entry(name,mode)
        elif stat.S_ISLNK(mode): entry(name,mode,os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(mode): entry(name,mode,p.read_bytes())
        else: raise ValueError(name)
base=output.parent/'base.gz'
if not base.exists():
    with gzip.open(base.with_suffix('.building'),'wb',compresslevel=1) as fp:
        pack_tree(root)
        entry('dev/console',stat.S_IFCHR|0o600,b'',5,1)
        entry('dev/null',stat.S_IFCHR|0o666,b'',1,3)
        entry('labmod',stat.S_IFDIR|0o755)
        for m in ('failover','net_failover','virtio_mmio','virtio_net'):
            f=mods/(m+'.ko')
            entry('labmod/'+f.name,stat.S_IFREG|0o644,f.read_bytes())
        entry('TRAILER!!!')
    base.with_suffix('.building').replace(base)
with output.open('wb') as dst:
    dst.write(base.read_bytes())
    with gzip.GzipFile(fileobj=dst,mode='wb',compresslevel=1) as fp:
        entry('lab',stat.S_IFDIR|0o755)
        pack_tree(extra,'lab/')
        entry('TRAILER!!!')
