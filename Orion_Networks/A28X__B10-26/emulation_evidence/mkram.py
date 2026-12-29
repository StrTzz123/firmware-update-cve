"""Build Linux newc without creating host device nodes or following guest links."""
import os,stat,struct
from pathlib import Path
from ubireader.ubi_io import ubi_file,leb_virtual_file
from ubireader.ubi import ubi
from ubireader.ubifs import ubifs,walk
W,R,O = map(lambda v:Path(os.environ[v]),('W','R','O'))
K=Path.home()/'datasets/kernels/mipseb'
source=W/'rpm/rootfs.ubi'
u=ubi(ubi_file(str(source),131072,0,source.stat().st_size))
v=u.images[0].volumes['rootfs']
fs=ubifs(leb_virtual_file(u,v.get_blocks(u.blocks)))
nodes={}; bad=[]
walk.index(fs,fs.master_node.root_lnum,fs.master_node.root_offs,nodes,bad)
assert not bad,bad
f=(W/'image.cpio').open('wb')
listing=(O/'ubifs_manifest.txt').open('w')
serial=0
def write(s):
    f.write(s); f.write(b'\0'*(-len(s)%4))
def add(name,mode,data=b'',uid=0,gid=0,dev=0,mtime=0):
    global serial
    serial+=1
    n=os.fsencode(name)+b'\0'
    fields=(serial,mode,uid,gid,1,int(mtime),len(data),0,0,os.major(dev),os.minor(dev),len(n),0)
    h='070701'+''.join('%08x'%x for x in fields)
    assert len(h)==110
    write(h.encode()+n); write(data)
    print(stat.filemode(mode),uid,gid,len(data),'%d:%d'%(os.major(dev),os.minor(dev)),name,os.fsdecode(data) if stat.S_ISLNK(mode) else '',file=listing)
def descend(inum,base):
    for d in sorted(nodes[inum].get('dent',[]),key=lambda x:x.name):
        assert d.name not in ('.','..') and '/' not in d.name
        name=base+d.name
        n=nodes[d.inum]['ino']; m=n.mode
        p=R/name
        data=b''; dev=0
        if stat.S_ISREG(m):
            assert stat.S_ISREG(p.lstat().st_mode)
            data=p.read_bytes(); assert len(data)==n.size,(name,len(data),n.size)
        elif stat.S_ISLNK(m):
            data=os.fsencode(os.readlink(p))
        elif stat.S_ISCHR(m) or stat.S_ISBLK(m):
            dev=struct.unpack('<I',n.data[:4])[0]
        add(name,m,data,n.uid,n.gid,dev,n.mtime_sec)
        if stat.S_ISDIR(m):
            assert stat.S_ISDIR(p.lstat().st_mode)
            descend(d.inum,name+'/')
descend(1,'')
print('UBIFS entries:',serial)
assert not (R/'lab').exists()
add('lab',0o40755)
for name in ('mii.ko','pcnet32.ko'):
    add('lab/'+name,0o100644,(K/'modules'/name).read_bytes())
for name in ('boot','observe','services'):
    add('lab/'+name,0o100755,(O/('guest-'+name+'.sh')).read_bytes())
if os.environ.get('USE_BOOT_TREE')=='1':
    boot_files=sorted((W/'boot/447335530/kernel').iterdir())
    assert len(boot_files)==3
    for item in boot_files:
        assert not item.is_symlink() and item.is_file()
        add('boot/'+item.name,0o100644,item.read_bytes())
add('TRAILER!!!',0)
f.close(); listing.close()
print('archive size:',f.tell() if not f.closed else (W/'image.cpio').stat().st_size)
