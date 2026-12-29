"""Pack unchanged firmware files plus /lab, with root-owned newc entries, without mknod on host."""
import os,stat,itertools,sys
from pathlib import Path
root = Path('_work/rootfs')
dest = sys.stdout.buffer
counter = itertools.count(1)
def entry(name,mode,data=b'',major=0,minor=0,mtime=0):
    fname = os.fsencode(name)+b'\0'
    fields = (next(counter),mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,1,major,minor,len(fname),0)
    head = b'070701'+b''.join(f'{v:08x}'.encode() for v in fields)+fname
    dest.write(head+b'\0'*(-len(head)%4))
    dest.write(data+b'\0'*(-len(data)%4))
def tree(d):
    for f in sorted(d.iterdir()):
        s=f.lstat()
        m=s.st_mode
        if stat.S_ISLNK(m): data=os.fsencode(os.readlink(f))
        elif stat.S_ISREG(m): data=f.read_bytes()
        elif stat.S_ISDIR(m) or stat.S_ISFIFO(m): data=b''
        else: raise ValueError(f)
        entry(str(f.relative_to(root)),m,data,mtime=int(s.st_mtime))
        if stat.S_ISDIR(m): tree(f)
tree(root)
entry('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
entry('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
entry('lab',stat.S_IFDIR|0o755)
for f in sorted(Path('_work/lab').iterdir()):
    entry('lab/'+f.name,stat.S_IFREG|0o755,f.read_bytes())
entry('TRAILER!!!',0)
