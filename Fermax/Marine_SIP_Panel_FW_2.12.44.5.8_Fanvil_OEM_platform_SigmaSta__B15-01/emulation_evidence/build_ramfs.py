"""Merge unpacked trees at their firmware mountpoints into a disposable newc archive."""
import os,stat,sys
from pathlib import Path
B=Path(os.environ['BASE'])
W=B/'_work'
K=Path.home()/'datasets/kernels/arm_virt'
mode=sys.argv[1]
assert mode in ('stock','normal','maintenance','noaudio','managed')
n=0
def add(name,bits,data=b'',maj=0,minor=0,mtime=0):
    global n
    n+=1
    nm=os.fsencode(name)+b'\0'
    fields=(n,bits,0,0,2 if stat.S_ISDIR(bits) else 1,mtime,len(data),0,0,maj,minor,len(nm),0)
    out.write(b'070701'+b''.join(('%08x'%v).encode() for v in fields)+nm)
    out.write(b'\0'*(-out.tell()%4))
    out.write(data)
    out.write(b'\0'*(-out.tell()%4))
def walk(root,prefix):
    for p in sorted(root.iterdir()):
        name=prefix+p.name
        s=p.lstat()
        if stat.S_ISDIR(s.st_mode):
            add(name,s.st_mode,mtime=int(s.st_mtime))
            walk(p,name+'/')
        elif stat.S_ISLNK(s.st_mode):
            add(name,s.st_mode,os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(s.st_mode):
            data=p.read_bytes()
            if mode!='stock' and name in ('etc/init.d/sigmastar_init.sh','customer/demo.sh'):
                data=(B/'out'/mode/p.name).read_bytes()
            add(name,s.st_mode,data,mtime=int(s.st_mtime))
        else: raise ValueError(name)
with (W/(mode+'.cpio')).open('wb') as out:
    walk(W/'rootfs','')
    walk(W/'part2','customer/')
    walk(W/'part3','config/')
    add('dev/console',stat.S_IFCHR|0o600,b'',5,1)
    add('dev/null',stat.S_IFCHR|0o666,b'',1,3)
    add('lab',stat.S_IFDIR|0o755)
    for mod in ['virtio_mmio','failover','net_failover','virtio_net','virtio-rng']:
        add('lab/'+mod+'.ko',stat.S_IFREG|0o644,(K/'modules'/(mod+'.ko')).read_bytes())
    if mode in ('noaudio','managed'):
        add('lab/audio.so',stat.S_IFREG|0o755,(W/'noaudio.so').read_bytes())
        add('lab/rename_nic',stat.S_IFREG|0o755,(W/'rename_nic').read_bytes())
    if mode=='normal': add('lab/audio.so',stat.S_IFREG|0o755,(W/'audio.so').read_bytes())
    add('init',stat.S_IFREG|0o755,(B/'out'/'init.sh').read_bytes())
    add('lab/report',stat.S_IFREG|0o755,(B/'out'/'report.sh').read_bytes())
    add('TRAILER!!!',0)
    out.write(b'\0'*(-out.tell()%512))
    print(mode, n, 'entries including trailer,',out.tell(),'bytes')
