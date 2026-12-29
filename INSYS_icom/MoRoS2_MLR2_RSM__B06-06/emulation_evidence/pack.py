"""Combine original initramfs, /cramfs data tree and optional guest-only lab files."""
import os,stat,sys
from pathlib import Path
w=Path('_work')
raw=bytearray((w/'336668.raw').read_bytes())
idx=0
def record(name,mode,data=b'',major=0,minor=0):
    global idx
    idx+=1
    s=name.encode()+b'\0'
    fields=(idx,mode,0,0,1,0,len(data),0,0,major,minor,len(s),0)
    raw.extend(b'070701'+(''.join('%08x'%i for i in fields)).encode()+s)
    raw.extend(b'\0'*(-len(raw)%4))
    raw.extend(data)
    raw.extend(b'\0'*(-len(raw)%4))
def addtree(root,dst):
    for f in sorted(root.rglob('*')):
        mode=f.lstat().st_mode
        name=str(dst/f.relative_to(root))
        record(name,mode,os.readlink(f).encode() if f.is_symlink() else f.read_bytes() if f.is_file() else b'')
record('dev/console',stat.S_IFCHR|0o600,b'',5,1)
record('dev/null',stat.S_IFCHR|0o666,b'',1,3)
addtree(w/'data',Path('cramfs'))
if len(sys.argv)>2: addtree(Path(sys.argv[2]),Path('.'))
record('TRAILER!!!',0)
raw.extend(b'\0'*(-len(raw)%512))
Path(sys.argv[1]).write_bytes(raw)
