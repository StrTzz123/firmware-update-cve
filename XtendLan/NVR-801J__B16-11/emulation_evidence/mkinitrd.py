"""Pack /dev nodes in newc without creating privileged files on the host."""
from pathlib import Path
import gzip,os,stat,sys,json
W,O=map(lambda k:Path(os.environ[k]),('W','O'))
K=Path.home()/'datasets/kernels/arm_virt'
mode=sys.argv[1]
root=W/'rootfs'
n=0
f=gzip.open(W/(mode+'.cpio.gz'),'wb',compresslevel=2)
def emit(name,md,data=b'',maj=0,mi=0):
    global n
    n+=1
    fname=os.fsencode(name)+b'\x00'
    fields=(n,md,0,0,2 if stat.S_ISDIR(md) else 1,0,len(data),0,0,maj,mi,len(fname),0)
    header=b'070701'+b''.join(b'%08x'%v for v in fields)+fname
    f.write(header+b'\0'*(-len(header)%4)+data+b'\0'*(-len(data)%4))
for item in sorted(root.rglob('*')):
    name=str(item.relative_to(root))
    md=item.lstat().st_mode
    if stat.S_ISLNK(md): data=os.fsencode(os.readlink(item))
    elif stat.S_ISREG(md): data=item.read_bytes()
    else: assert stat.S_ISDIR(md); data=b''
    if name=='etc/init.d/rcS' and mode=='app':
        # Diagnostic image only. Retain the original init, module sequence and mounted resources.
        old=b'dvrHelper /lib/modules /var/Sofia 127.0.0.1 9578 1'
        assert data.count(old)==1
        data=data.replace(old,b'echo LAB_FOREGROUND_APP\n/bin/sh /usr/sbin/app\necho LAB_APP_EXIT=$?')
    emit(name,md,data)
for name,(maj,mi) in json.loads((W/'nodes.json').read_text()).items():
    emit(name,stat.S_IFCHR|0o777,b'',maj,mi)
if mode=='vendor':
    emit('init',stat.S_IFLNK|0o777,b'sbin/init')
else:
    emit('lab',stat.S_IFDIR|0o755)
    for mod in ('virtio_mmio','failover','net_failover','virtio_net'):
        emit('lab/'+mod+'.ko',stat.S_IFREG|0o644,(K/'modules'/(mod+'.ko')).read_bytes())
    script='initial-init.sh' if mode=='initial' else 'virt-init.sh'
    emit('init',stat.S_IFREG|0o755,(O/script).read_bytes())
    observer={'initial':'initial-observe.sh','virt':'observe.sh'}.get(mode,'observe-detail.sh')
    emit('lab/observe',stat.S_IFREG|0o755,(O/observer).read_bytes())
emit('TRAILER!!!',0)
f.close()
print(mode,n-1,'entries')
