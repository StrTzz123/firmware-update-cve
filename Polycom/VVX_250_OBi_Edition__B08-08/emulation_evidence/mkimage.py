"""Rebuild initramfs using the vendor CPIO and UBIFS file modes, plus a boot observation layer."""
from pathlib import Path
import os, sys, stat, itertools
from ubireader.ubifs import ubifs, walk
from ubireader.ubi_io import ubi_file
from ubireader.utils import guess_leb_size
w=Path(os.environ["W"])
src=Path(__file__).resolve().parent
k=Path(os.environ['KDIR'])
mode=sys.argv[1]
seq=itertools.count(100000)
def entry(f, name, m, data=b'', uid=0, gid=0):
    s=os.fsencode(name)+b'\0'
    header=(next(seq),m,uid,gid,1,0,len(data),0,0,0,0,len(s),0)
    f.write(('070701'+''.join('%08x'%v for v in header)).encode()+s)
    f.write(b'\0'*(-f.tell()%4))
    f.write(data)
    f.write(b'\0'*(-f.tell()%4))

def app(f, num, path):
    inode=nodes[num]
    ino=inode['ino']
    p=w/'rootfs'/path
    assert stat.S_IFMT(ino.mode)==stat.S_IFMT(p.lstat().st_mode)
    if stat.S_ISREG(ino.mode):
        data=p.read_bytes()
        assert len(data)==ino.size, path
    elif stat.S_ISLNK(ino.mode): data=os.fsencode(os.readlink(p))
    elif stat.S_ISDIR(ino.mode): data=b''
    else: raise ValueError(path)
    if path.endswith(('/obiapp','/obi.sh','/rcS','/S90spipguicore','/strace')): print(path,oct(ino.mode),ino.uid,ino.gid)
    entry(f,path,ino.mode,data,ino.uid,ino.gid)
    for d in inode.get('dent',()):
        assert '/' not in d.name and d.name not in ('.','..')
        app(f, d.inum, path+'/'+d.name)

base=w/'merged.cpio'
if not base.exists():
    path=str(w/'app.ubifs')
    ufile=ubi_file(path,guess_leb_size(path),0,None)
    u=ubifs(ufile)
    nodes={}
    walk.index(u,u.master_node.root_lnum,u.master_node.root_offs,nodes,[])
    with (w/'pending.cpio').open('wb') as f:
        f.write((w/'initramfs.bin').read_bytes())
        app(f,1,'usr/local')
        entry(f,'TRAILER!!!',0)
    ufile.close()
    (w/'pending.cpio').rename(base)
    print('combined bytes',base.stat().st_size)
with (w/'boot.cpio').open('wb') as f:
    f.write(base.read_bytes())
    entry(f,'lab',0o40755)
    for mod in ('virtio_mmio','failover','net_failover','virtio_net'):
        entry(f,'lab/'+mod+'.ko',0o100644,(k/'modules'/(mod+'.ko')).read_bytes())
    entry(f,'lab/mode',0o100644,(mode+'\n').encode())
    if mode=='display':
        obi='usr/local/root/obi/obi.sh'
        script=(w/'rootfs'/obi).read_bytes()
        assert script.count(b'\n./obiapp &')==1
        entry(f,obi,0o100755,script.replace(b'\n./obiapp &',b'\n/usr/local/bin/strace -tt -o /tmp/obi.start -e trace=file,bind,listen,nanosleep,ioctl ./obiapp &\nwait $!\necho "B08-08 traced obiapp status=$?"'))
    if mode=='full':
        # Report the real child's exit. Keep the first invocation untraced.
        obi='usr/local/root/obi/obi.sh'
        script=(w/'rootfs'/obi).read_bytes()
        assert script.count(b'\n./obiapp &')==1
        entry(f,obi,0o100755,script.replace(b'\n./obiapp &', b'\n( ./obiapp; rc=$?; echo "B08-08 untraced obiapp status=$rc"; echo "$rc" > /lab/exited ) &'))
        with (w.parent/'sample.fw').open('rb') as srcfile:
            srcfile.seek(1688)
            data=srcfile.read(64+10378756)
            assert data[:4]==bytes.fromhex('27051956')
            entry(f,'lab/uImage',0o100400,data)
    for name in ['start','observe']:
        entry(f,'lab/'+name,0o100755,(src/(name+('-baseline' if mode=='baseline' else ('-'+mode if mode in ('extended','display','full') else ''))+'.sh')).read_bytes())
    entry(f,'TRAILER!!!',0)
    print(mode, 'boot bytes',f.tell())
