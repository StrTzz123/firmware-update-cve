#!/usr/bin/env python3
"""Add lab instruments to a stock newc initramfs. All changes stay in the guest."""
from pathlib import Path
import gzip, itertools, shutil, sys
work=Path('_work')
out=Path('out')
modules=Path.home()/'datasets/kernels/arm_virt/modules'
counter=itertools.count(0x380000)
def entry(name, mode, body=b'', rdev=(0,0)):
    name=name.encode()+b'\0'
    fields=(next(counter),mode,0,0,1,0,len(body),0,0,*rdev,len(name),0)
    f.write(b'070701'+(''.join('%08x'%i for i in fields)).encode()+name)
    f.write(b'\0'*(-(110+len(name))%4))
    f.write(body+b'\0'*(-len(body)%4))
shutil.copyfile(work/'stock.cpio.gz',work/'virt.cpio.gz')
with gzip.open(work/'virt.cpio.gz','ab',compresslevel=1) as f:
    entry('dev/console',0o20600,rdev=(5,1))
    entry('dev/null',0o20666,rdev=(1,3))
    entry('lab',0o40755)
    for name in ('virtio_mmio','failover','net_failover','virtio_net','virtio-rng'):
        entry('lab/'+name+'.ko',0o100644,(modules/(name+'.ko')).read_bytes())
    entry('lab/init',0o100755,(out/'guest-init.sh').read_bytes())
    entry('lab/observe',0o100755,(out/'observe.sh').read_bytes())
    tab=(work/'image/etc/inittab').read_bytes()+b'\n::once:/lab/observe\n'
    entry('etc/inittab',0o100755,tab)
    if len(sys.argv)>1:
        entry('lab/extra',0o100755,Path(sys.argv[1]).read_bytes())
    entry('TRAILER!!!',0)
