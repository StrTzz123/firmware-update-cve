"""Assemble a newc archive directly from UBIFS metadata without host mounts."""
from pathlib import Path
import os,stat,json,sys
target=sys.argv[1]
out=Path('_work/boot.cpio').open('wb')
ino=0
def put(name,mode=0o100755,data=b'',uid=0,gid=0,mtime=0,major=0,minor=0):
    global ino
    ino+=1
    def emit(data):
        out.write(data)
        out.write(b'\0'*(-out.tell()%4))
    bname=name.encode()+b'\0'
    hdr=(ino,mode,uid,gid,1,mtime,len(data),0,0,major,minor,len(bname),0)
    emit(b'070701'+(''.join('%08x'%(v&0xffffffff) for v in hdr)).encode()+bname)
    emit(data)
meta=json.loads(Path('_work/meta.json').read_text())
for source,(mode,uid,gid,mtime) in sorted(meta.items()):
    p=Path(source)
    if source in ('_work/root','_work/slcore'): continue
    name=source.split('/',2)[2]
    if p.parts[1]=='slcore': name='opt/slcore/'+name
    if stat.S_ISLNK(mode): data=os.readlink(p).encode()
    elif stat.S_ISREG(mode): data=p.read_bytes()
    elif stat.S_ISDIR(mode): data=b''
    else: raise ValueError(source)
    put(name,mode,data,uid,gid,mtime)
put('dev/console',0o20600,major=5,minor=1)
put('dev/null',0o20666,major=1,minor=3)
put('lab',0o40755)
for name in ['start','watch']:
    put('lab/'+name,data=Path('out/guest-'+name+'.sh').read_bytes())
put('lab/target',0o100644,(target+'\n').encode())
if target=='virt':
    kdir=Path.home()/'datasets/kernels/arm_virt/modules'
    for mod in 'virtio_mmio failover net_failover virtio_net virtio-rng virtio_console'.split():
        put('lab/'+mod+'.ko',0o100644,(kdir/(mod+'.ko')).read_bytes())
put('TRAILER!!!',0)
out.write(b'\0'*(-out.tell()%512))
print(target,ino-1,out.tell())
out.close()
