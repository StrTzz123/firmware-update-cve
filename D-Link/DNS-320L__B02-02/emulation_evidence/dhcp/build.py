#!/usr/bin/env python3
"""Build the initramfs with in-archive device nodes. All paths are relative to B02-02."""
import os, stat, sys, pathlib, itertools, time
P=pathlib.Path
base=P('_work/rootfs')
k=P.home()/'datasets/kernels/arm_virt/modules'
seq=itertools.count(1)
out=open('_work/ramfs.cpio','wb')
def pad():
    out.write(b'\0'*(-out.tell()%4))
def entry(name,mode,content=b'',rdev=(0,0),mtime=0):
    n=os.fsencode(name)+b'\0'
    vals=(next(seq),mode,0,0,1,mtime,len(content),0,0,*rdev,len(n),0)
    out.write(b'070701'+b''.join(b'%08x'%v for v in vals)+n)
    pad()
    out.write(content)
    pad()
def put(name,path):
    st=path.lstat()
    if stat.S_ISREG(st.st_mode): b=path.read_bytes()
    elif stat.S_ISDIR(st.st_mode): b=b''
    elif stat.S_ISLNK(st.st_mode): b=os.fsencode(os.readlink(path))
    else: raise ValueError(path)
    entry(name,st.st_mode,b,mtime=int(st.st_mtime))
for path in sorted(base.rglob('*')):
    put(str(path.relative_to(base)),path)
entry('dev/console',stat.S_IFCHR|0o600,rdev=(5,1))
entry('dev/null',stat.S_IFCHR|0o666,rdev=(1,3))
entry('lab',stat.S_IFDIR|0o755)
for m in ('virtio_mmio','failover','net_failover','virtio_net','virtio-rng','virtio_console'):
    put('lab/'+m+'.ko',k/(m+'.ko'))
# The vendor checks the size of this exact SquashFS image before starting lighty_ssl.
put('usr/local/tmp/image.cfs',P('_work/root.sqfs'))
for name in ('start','observe'):
    entry('lab/'+name,stat.S_IFREG|0o755,P('out/'+name).read_bytes())
put('usr/local/config/certificate_https_all.pem',P('_work/certificate_https_all.pem'))
entry('TRAILER!!!',0)
print(out.tell(),'bytes',next(seq)-1,'entries incl. trailer')
out.close()
