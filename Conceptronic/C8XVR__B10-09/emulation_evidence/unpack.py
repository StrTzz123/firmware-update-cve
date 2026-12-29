from pathlib import Path
import stat,os
for n,start in [(1,5277236),(2,123056)]:
    dest=Path('_work/rootfs%d'%n)
    dest.mkdir()
    img=Path('_work/part%d/Image'%n).read_bytes()
    at=start
    syms=[]
    print('###',dest,'from kernel offset',start)
    while True:
        assert img[at:at+6]==b'070701',at
        ino,m,uid,gid,links,t,sz,maj,mi,rmaj,rmi,ns,ck=[int(img[at+6+j*8:at+14+j*8],16) for j in range(13)]
        name=os.fsdecode(img[at+110:at+110+ns-1])
        pos=(at+110+ns+3)&~3
        data=img[pos:pos+sz]
        at=(pos+sz+3)&~3
        if name=='TRAILER!!!': break
        f=dest/name
        assert not Path(name).is_absolute() and '..' not in Path(name).parts
        print(stat.filemode(m),uid,gid,sz,name,'-> '+os.fsdecode(data) if stat.S_ISLNK(m) else ('device %d:%d'%(rmaj,rmi) if stat.S_ISCHR(m) or stat.S_ISBLK(m) else ''))
        if stat.S_ISDIR(m): f.mkdir(exist_ok=True,parents=True)
        elif stat.S_ISREG(m):
            f.parent.mkdir(exist_ok=True,parents=True)
            f.write_bytes(data)
            f.chmod((m&0o777)|0o600)
        elif stat.S_ISLNK(m): syms.append((f,os.fsdecode(data)))
    for f,target in syms: f.symlink_to(target)
    Path('_work/base%d.cpio'%n).write_bytes(img[start:at]+bytes((start-at)%512))
    print('end',at)
