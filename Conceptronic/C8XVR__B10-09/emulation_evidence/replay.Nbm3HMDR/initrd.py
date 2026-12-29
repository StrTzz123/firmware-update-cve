#!/usr/bin/env python3
from pathlib import Path
from itertools import count
from stat import S_IFDIR,S_IFREG
import os
B=Path.home()/'lab_runs/B10-09'
K=Path.home()/'datasets/kernels/arm_virt'
O,W=Path(__file__).resolve().parent,B/'_work'
def add(f,name,mode,data=b''):
    key=name.encode()+b'\0'
    fields=(next(ino),mode,0,0,1,0,len(data),0,0,0,0,len(key),0)
    f.write(b'070701'+b''.join(b'%08x'%x for x in fields)+key)
    f.write(bytes(-f.tell()%4)); f.write(data); f.write(bytes(-f.tell()%4))
for n in ['1','2']:
    ino=count(100000)
    with (W/('guest'+n+'.cpio')).open('wb') as f:
        f.write((W/('base'+n+'.cpio')).read_bytes())
        add(f,'lab',S_IFDIR|0o755)
        for script in ['early','observe']:
            add(f,'lab/'+script,S_IFREG|0o755,(O/(script+'.sh')).read_bytes())
        for mod in ['virtio_mmio','failover','net_failover','virtio_net','virtio-rng']:
            name=mod+'.ko'
            add(f,'lab/'+name,S_IFREG|0o644,(K/'modules'/name).read_bytes())
        for name in ['WebComponents.exe','gui_res.tar.lzma','new_10.bin','player.zip','start.sh','sys_app.tar.lzma','uImage','webs.tar.lzma']:
            add(f,'home/hik/'+name,S_IFREG|(0o755 if name=='start.sh' else 0o644),(W/('part'+n)/name).read_bytes())
        add(f,'TRAILER!!!',0)
        f.write(bytes(-f.tell()%512))
        print('guest'+n+'.cpio',f.tell())

