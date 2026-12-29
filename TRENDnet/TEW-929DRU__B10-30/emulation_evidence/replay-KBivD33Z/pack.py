"""Pack regular files and links with uid/gid 0. Restore the missing /dev/console in newc directly."""
import os,stat,sys
from pathlib import Path
f=sys.stdout.buffer
def pad():
    f.write(b'\0'*(-f.tell()%4))
def entry(name,mode,content=b'',mtime=0,major=0,minor=0):
    entry.ino+=1
    name=os.fsencode(name)+b'\0'
    fields=(entry.ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(content),0,0,major,minor,len(name),0)
    f.write(b'070701'+b''.join(b'%08x'%v for v in fields))
    f.write(name); pad(); f.write(content); pad()
entry.ino=0
def tree(path,root):
    st=path.lstat()
    name=str(path.relative_to(root))
    if path.is_symlink(): buf=os.fsencode(os.readlink(path))
    elif path.is_file(): buf=path.read_bytes()
    elif path.is_dir(): buf=b''
    else: raise ValueError(name)
    if name!='.': entry(name,st.st_mode,buf,int(st.st_mtime))
    if stat.S_ISDIR(st.st_mode):
        for child in sorted(path.iterdir()): tree(child,root)
for root in sys.argv[1:]: tree(Path(root),Path(root))
entry('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
if os.getenv('EARLY_NULL')=='1': entry('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
entry('TRAILER!!!',0)
f.write(b'\0'*(-f.tell()%512))
