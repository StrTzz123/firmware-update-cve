#!/usr/bin/env python3
"""Construct a guest-only RAM filesystem. No host mounts or mknod."""
import gzip, os, stat, sys
from pathlib import Path
sys.path.insert(0,str(Path.home()/"IotAgentQemu"))
from experiments.mvp_guardrailed_harness.vm_substrate import _NewcWriter, _CpioEntry

out=Path(__file__).resolve().parent
w=Path(os.environ.get('B13_ROOT',out.parent))/'_work'
root=w/'rootfs'
kernel=Path.home()/'datasets/kernels/mipseb'
mode=sys.argv[1]
with gzip.GzipFile(filename=str(w/(mode+'.cpio.gz')),mode='wb',mtime=0,compresslevel=3) as f:
    wr=_NewcWriter(f)
    def add(name,m,data=b'',dev=0):
        wr.add(_CpioEntry(name,m,data,dev))
    add('.',stat.S_IFDIR|0o755)
    for p in sorted(root.rglob('*')):
        name=p.relative_to(root).as_posix()
        m=p.lstat().st_mode
        if stat.S_ISLNK(m):
            add(name,m,os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(m):
            add(name,m,p.read_bytes())
        elif stat.S_ISDIR(m):
            add(name,m)
    for name,major,minor in [('console',5,1),('null',1,3),('ttyS0',4,64)]:
        add('dev/'+name,stat.S_IFCHR|0o600,dev=os.makedev(major,minor))
    for mod in ['mii.ko','pcnet32.ko']:
        add('lab/'+mod,stat.S_IFREG|0o644,(kernel/'modules'/mod).read_bytes())
    if mode=='bridged':
        modroot=w/'linux/lib/modules/4.19.0-21-4kc-malta/kernel'
        for module in ['net/llc/llc','net/802/stp','net/bridge/bridge','drivers/net/dummy',
                       'net/netfilter/x_tables','net/netfilter/xt_tcpudp','net/ipv4/netfilter/ip_tables',
                       'net/ipv4/netfilter/iptable_filter','net/ipv4/netfilter/iptable_mangle']:
            fn=modroot/(module+'.ko')
            add('lab/'+fn.name,stat.S_IFREG|0o644,fn.read_bytes())
    add('lab/busybox',stat.S_IFREG|0o755,(w/'tools/bin/busybox').read_bytes())
    add('lab/mode',stat.S_IFREG|0o644,(mode+'\n').encode())
    add('init',stat.S_IFREG|0o755,(out/'init.sh').read_bytes())
    wr.finish()
