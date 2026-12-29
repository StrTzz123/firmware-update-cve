#!/usr/bin/env python3
"""Build a Linux newc initramfs from the SquashFS manifest. No host mknod."""
from pathlib import Path
import os,stat,sys
O,W,R=map(lambda x:Path(os.environ[x]),('O','W','R'))
out=open(W/'firmware.cpio','wb')
ino=0
def emit(name,mode,data=b'',major=0,minor=0,mtime=0):
    global ino
    ino+=1
    name=os.fsencode(name)+b'\0'
    header=[ino,mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,major,minor,len(name),0]
    for s in [b'070701'+b''.join(b'%08x'%x for x in header)+name,data]:
        out.write(s)
        out.write(b'\0'*(-len(s)%4))
for line in (O/'squashfs.lst').read_text(errors='surrogateescape').splitlines():
    a,name=line.split(' squashfs-root',1)
    assert 'root/root' in a
    if not name: continue
    name=name[1:].split(' -> ',1)[0]
    assert name and not name.startswith('/') and '..' not in Path(name).parts
    if name=='dev/console':
        emit(name,stat.S_IFCHR|0o600,b'',5,1)
        continue
    p=R/name
    st=p.lstat()
    mode=stat.S_IFMT(st.st_mode)
    assert stat.filemode(mode)[0]==a[0] and a[0] in '-ld'
    for ix,c in enumerate(a[1:10]):
        if c in 'rwxt': mode|=1<<(8-ix)
        if c=='t': mode|=stat.S_ISVTX
    data=os.fsencode(os.readlink(p)) if p.is_symlink() else p.read_bytes() if p.is_file() else b''
    emit(name,mode,data,mtime=int(st.st_mtime))
print('Firmware entries excluding root:',ino)
assert ino==3788
emit('TRAILER!!!',0)
out.write(b'\0'*(-out.tell()%512))
out.close()
