"""Pack the original UBIFS tree plus an ARM virt boot helper. No host mounts."""
from pathlib import Path
import os, stat, sys, itertools
root,work,out,kdir=[Path(os.environ[k]) for k in ('RF','WORK','OUT','KDIR')]
serial=itertools.count(1)
run=sys.argv[1] if len(sys.argv)>1 else 'run1'
assert run in ('run1','run2','run3')
variant=run!='run1'
def pad(n): stream.write(b'\0'*(-stream.tell()%n))
def record(name,mode,body=b'',dev=(0,0)):
    name=os.fsencode(name)+b'\0'
    fields=(next(serial),mode,0,0,2 if stat.S_ISDIR(mode) else 1,0,len(body),0,0,*dev,len(name),0)
    stream.write(b'070701'+(''.join('%08x'%x for x in fields)).encode()+name)
    pad(4);stream.write(body);pad(4)
def subtree(base):
    for p in sorted(base.iterdir()):
        name=p.relative_to(root).as_posix()
        mode=p.lstat().st_mode
        if stat.S_ISLNK(mode): record(name,mode,os.fsencode(os.readlink(p)))
        elif stat.S_ISDIR(mode):
            record(name,mode);subtree(p)
        elif stat.S_ISREG(mode):
            data=p.read_bytes()
            if variant and name=='etc/system/wait':
                import difflib
                old=data
                assert old.count(b'\n/usr/sbin/qrtr-ns\n')==1
                data=old.replace(b'\n/usr/sbin/qrtr-ns\n',b'\n/usr/sbin/qrtr-ns &\n')
                (out/(run+'-wait.diff')).write_text(''.join(difflib.unified_diff(old.decode().splitlines(True), data.decode().splitlines(True),'firmware/'+name,'initramfs/'+name)))
            record(name,mode,data)
        else: raise ValueError(name)
with (work/('boot.cpio' if run=='run1' else run+'.cpio')).open('wb') as stream:
    subtree(root)
    assert not (root/'lab').exists()
    for n,maj,minor in [('console',5,1),('null',1,3),('ttyAMA0',204,64)]:
        record('dev/'+n,stat.S_IFCHR|0o600,dev=(maj,minor))
    record('lab',0o40755)
    for m in ['virtio_mmio','failover','net_failover','virtio_net']:
        record('lab/'+m+'.ko',0o100644,(kdir/'modules'/(m+'.ko')).read_bytes())
    for f in ['init','observer']:
        record('lab/'+f,0o100755,(out/(('observer'+run[-1] if f=='observer' and variant else f)+'.sh')).read_bytes())
    record('TRAILER!!!',0)
    pad(512)
    print("newc bytes", stream.tell(), "entries", next(serial)-2)
