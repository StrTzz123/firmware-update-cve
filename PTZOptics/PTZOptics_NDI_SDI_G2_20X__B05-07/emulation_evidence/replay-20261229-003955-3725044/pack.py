"""Assemble newc in memory including early device nodes, without host mknod or following symlinks."""
import os,stat,sys
from pathlib import Path
work=Path(os.environ['WORK'])
out=Path(os.environ['OUT'])
root=work/'rootfs'
modules=Path.home()/'datasets/kernels/arm_virt/modules'
mode=sys.argv[1]
assert mode in ('baseline','web','cold','minimal')
buf=bytearray()
ino=0
def add(name,perm,data=b'',major=0,minor=0):
    global ino
    ino+=1
    name=os.fsencode(name)+b'\0'
    fields=[ino,perm,0,0,2 if stat.S_ISDIR(perm) else 1,0,len(data),0,0,major,minor,len(name),0]
    buf.extend(b'070701'+(''.join('%08x'%x for x in fields)).encode()+name)
    buf.extend(b'\0'*(-len(buf)%4))
    buf.extend(data)
    buf.extend(b'\0'*(-len(buf)%4))
for p in sorted(root.rglob('*')):
    rel=p.relative_to(root).as_posix()
    st=p.lstat()
    if stat.S_ISLNK(st.st_mode): add(rel,stat.S_IFLNK|0o777,os.fsencode(os.readlink(p)))
    elif stat.S_ISDIR(st.st_mode): add(rel,stat.S_IFDIR|(0o1777 if rel=='tmp' else 0o755))
    elif stat.S_ISREG(st.st_mode): add(rel,st.st_mode,p.read_bytes())
    else: raise ValueError(rel)
print('Rootfs entries:',ino)
add('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
add('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
add('lab',stat.S_IFDIR|0o755)
add('lab/mode',0o100644,mode.encode()+b'\n')
for mod in ['virtio_mmio','failover','net_failover','virtio_net']:
    add('lab/'+mod+'.ko',0o100644,(modules/(mod+'.ko')).read_bytes())
add('init',0o100755,(out/'init.sh').read_bytes())
add('lab/observe.sh',0o100755,(out/'observe.sh').read_bytes())
add('TRAILER!!!',0)
buf.extend(b'\0'*(-len(buf)%512))
(work/(mode+'.cpio')).write_bytes(buf)
print(mode, len(buf),'bytes')
