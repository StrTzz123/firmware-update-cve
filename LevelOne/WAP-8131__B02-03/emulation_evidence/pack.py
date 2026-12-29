#!/usr/bin/env python3
"""Assemble a newc archive without creating any device nodes on the host."""
import gzip,os,stat,sys
from pathlib import Path
w=Path('_work')
assert not (w/'rootfs'/'lab').exists()
fp=gzip.GzipFile(str(w/'fw.cpio.gz'),'wb',compresslevel=2,mtime=0)
ino=0
def add(name,mode,data=b'',major=0,minor=0,mtime=0):
    global ino
    ino+=1
    n=os.fsencode(name)+b'\0'
    header=b'070701'+b''.join(b'%08x'%i for i in
        (ino,mode,0,0,1,mtime,len(data),0,0,major,minor,len(n),0))
    fp.write(header+n+bytes(-(len(header)+len(n))%4))
    fp.write(data+bytes(-len(data)%4))
def tree(d,prefix):
    for f in sorted(d.iterdir()):
        name=prefix+f.name
        st=f.lstat()
        mode=st.st_mode
        if stat.S_ISDIR(mode):
            add(name,mode,mtime=int(st.st_mtime))
            tree(f,name+'/')
        elif stat.S_ISLNK(mode):
            add(name,mode,os.fsencode(os.readlink(f)),mtime=int(st.st_mtime))
        elif stat.S_ISREG(mode):
            add(name,mode,f.read_bytes(),mtime=int(st.st_mtime))
        else: raise ValueError(f)
tree(w/'rootfs','')
add('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
add('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
add('lab',stat.S_IFDIR|0o755)
tree(w/'lab','lab/')
add('TRAILER!!!',0)
fp.close()
print(f'{ino} archive records; {(w/"fw.cpio.gz").stat().st_size} compressed bytes')
