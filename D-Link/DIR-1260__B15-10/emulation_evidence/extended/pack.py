"""Build the guest cpio as an ordinary host user. Never follow vendor symlinks."""
import gzip, os, re, stat
from pathlib import Path
base=Path.cwd()
work=base/'_work'
out=base/'out'
root=work/'rootfs'
kernel_dir=Path.home()/'datasets/kernels'
modules=kernel_dir/'malta_419_modules'
ino=0
def entry(f,name,mode,data=b'',major=0,minor=0):
    global ino
    ino+=1
    key=os.fsencode(name)+b'\x00'
    fields=(ino,mode,0,0,1,0,len(data),0,0,major,minor,len(key),0)
    h=b'070701'+b''.join(b'%08x'%n for n in fields)+key
    f.write(h+b'\x00'*(-len(h)%4))
    f.write(data+b'\x00'*(-len(data)%4))
def tree(f,folder):
    for path in sorted(folder.iterdir()):
        mode=path.lstat().st_mode
        name=path.relative_to(root).as_posix()
        if stat.S_ISLNK(mode):
            entry(f,name,mode,os.fsencode(os.readlink(path)))
        elif stat.S_ISDIR(mode):
            entry(f,name,mode)
            tree(f,path)
        elif stat.S_ISREG(mode):
            entry(f,name,mode,path.read_bytes())
        else:
            raise ValueError(name)
with gzip.GzipFile(str(work/'boot.cpio.gz'),'wb',compresslevel=1,mtime=0) as f:
    tree(f,root)
    print('vendor files, symlinks and directories (excludes root)',ino)
    count=0
    for line in (out/'layout.txt').read_text().splitlines():
        m=re.match(r'^([cb])([rwx-]{9})\s+0/0\s+(\d+),\s*(\d+)\s+\S+\s+\S+\s+squashfs-root/(dev/\S+)$',line)
        if m:
            kind,perm,maj,minor,name=m.groups()
            mode=(stat.S_IFCHR if kind=='c' else stat.S_IFBLK) | int(''.join('0' if x=='-' else '1' for x in perm),2)
            entry(f,name,mode,b'',int(maj),int(minor))
            count+=1
    assert count==137,count
    print('original device nodes in cpio',count)
    entry(f,'lab',0o40755)
    for n in ['mii.ko','pcnet32.ko']:
        entry(f,'lab/'+n,0o100644,(modules/n).read_bytes())
    # The helper's uClibc loader does not support invocation as a program.
    # Redirect only the demo helper's PT_INTERP to its private copy under /lab.
    bb=(Path.home()/'datasets/ac1206/squashfs-root/bin/busybox').read_bytes()
    assert bb.count(b'/lib/ld-uClibc.so.0')==1
    entry(f,'lab/busybox',0o100755,bb.replace(b'/lib/ld-uClibc.so.0', b'/lab/ld-uClibc.so.0'))
    for n in ['libm.so.0','libcrypt.so.0','libc.so.0','ld-uClibc.so.0']:
        entry(f,'lab/'+n,0o100755,(Path.home()/'datasets/ac1206/squashfs-root/lib'/n).read_bytes())
    for n in ['init','observe.sh']:
        entry(f,'lab/'+n,0o100755,(out/n).read_bytes())
    entry(f,'TRAILER!!!',0)
    print('entries including trailer',ino)
