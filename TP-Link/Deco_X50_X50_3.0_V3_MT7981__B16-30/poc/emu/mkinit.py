"""Build a root-owned newc archive without privileges or following guest links."""
import os, stat, sys
from pathlib import Path
w=Path(os.environ['W'])
fp=sys.stdout.buffer
idx=0
def add(name, mode, data=b'', major=0, minor=0, mtime=0):
    global idx
    idx+=1
    name=os.fsencode(name)+b'\0'
    nums=(idx,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(name),0)
    h=b'070701'+b''.join(b'%08x'%v for v in nums)+name
    fp.write(h+b'\0'*(-len(h)%4))
    fp.write(data+b'\0'*(-len(data)%4))
def tree(path, base):
    for p in sorted(path.iterdir()):
        s=p.lstat()
        name=str(p.relative_to(base))
        m=s.st_mode
        if stat.S_ISLNK(m): data=os.fsencode(os.readlink(p))
        elif stat.S_ISREG(m): data=p.read_bytes()
        elif stat.S_ISDIR(m): data=b''
        else: raise ValueError(p)
        add(name,m,data,mtime=int(s.st_mtime))
        if stat.S_ISDIR(m): tree(p,base)
for name in ['rootfs','extras']:
    tree(w/name,w/name)
for name,major,minor,mode in [('console',5,1,0o600),('null',1,3,0o666),('ttyAMA0',204,64,0o600),('kmsg',1,11,0o600),('zero',1,5,0o666),('urandom',1,9,0o666),('random',1,8,0o666)]:
    add('dev/'+name,stat.S_IFCHR|mode,b'',major,minor)
add('TRAILER!!!',0)
