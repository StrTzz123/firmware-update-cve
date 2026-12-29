#!/usr/bin/env python3
from pathlib import Path
import hashlib,os,subprocess as sp,sys
w=Path(os.environ['W'])
part=w/'boot-readback.ext4'
sfs=w/'fw/rootfs.sfs'
def sha(f,n):
    h=hashlib.sha256()
    while n>0:
        b=f.read(min(n,4*1024*1024))
        if not b: raise ValueError('truncated disk')
        h.update(b)
        n-=len(b)
    return h.hexdigest()
size=sfs.stat().st_size
with sfs.open('rb') as f: expected=sha(f,size)
with (w/'sata.raw').open('rb') as f:
    f.seek(321*1024*1024)
    actual=sha(f,size)
    f.seek(1024*1024)
    with part.open('wb') as dst:
        for i in range(320):
            dst.write(f.read(1024*1024))
print('bytes compared at offset 321 MiB:',size)
print('supplied rootfs.sfs SHA-256',expected)
print('installed /dev/sda2 SHA-256',actual)
print('root partition matches:',actual==expected)
result=sp.run(['debugfs','-R','ls -l /',str(part)],capture_output=True,text=True,check=True)
print(result.stderr,result.stdout,sep='')
gone='rootfs.sfs' not in result.stdout and 'VERSIONS' in result.stdout
print('upgrade file removed from /dev/sda1:',gone)
if actual!=expected or not gone: sys.exit(1)
