#!/usr/bin/env python3
"""Unpack the two ZIP layers and the six length-prefixed F9 records. No mounts or device creation."""
from pathlib import Path, PurePosixPath
from zipfile import ZipFile
import stat, os, struct, zlib, hashlib
W=Path(os.environ['W'])
pkg=W/'pkg'
parts=W/'parts'
root=W/'rootfs'
for d in (pkg,parts,root,W/'res'):
    d.mkdir(exist_ok=True)
def unpack(z,d):
    with ZipFile(z) as f:
        for item in f.infolist():
            path=PurePosixPath(item.filename)
            assert not path.is_absolute() and '..' not in path.parts
            f.extract(item,d)
        print(Path(z).name, len(f.infolist()), 'ZIP entries, read with CRC checks')
unpack('sample.fw',pkg)
unpack(pkg/'res.zip',W/'res')
b=(pkg/'F9_sw_D19.bin').read_bytes()
print('First 56 bytes:',b[:56])
p=56
for name in ('stage1.bin','linux.uImage','fpga.bin','part3.elf','part4.elf','part5.bin'):
    n=struct.unpack_from('<I',b,p)[0]
    p+=4
    size=struct.unpack_from('<I',b,p+n-12)[0]
    assert size==n-12
    data=b[p:p+size]
    ver=b[p+size+4:p+n].strip(b'\0').decode()
    print(f'{name:16s} offset={p:9d} (0x{p:x}) size={size:9d} version={ver:7s} sha256={hashlib.sha256(data).hexdigest()}')
    (parts/name).write_bytes(data)
    p+=n
assert p==len(b)
u=(parts/'linux.uImage').read_bytes()
magic,hcrc,stamp,size,load,entry,dcrc=struct.unpack_from('>7I',u)
assert magic==0x27051956 and zlib.crc32(u[:4]+bytes(4)+u[8:64])==hcrc
assert size==len(u)-64 and zlib.crc32(u[64:])==dcrc
print('uImage CRCs OK; load=%#x entry=%#x' % (load,entry))
start=b.index(b'070701',15861,15861+len(u))
a=b[start:15861+len(u)]
p=0
count=0
links=[]
while True:
    assert a[p:p+6]==b'070701'
    ino,mode,uid,gid,nlink,mtime,s,ma,mi,rma,rmi,l,check=[int(a[j:j+8],16) for j in range(p+6,p+110,8)]
    path=a[p+110:p+110+l-1].decode()
    q=(p+110+l+3)&~3
    data=a[q:q+s]
    p=(q+s+3)&~3
    if path=='TRAILER!!!': break
    rel=PurePosixPath(path.lstrip('/'))
    assert '..' not in rel.parts
    target=root/rel
    target.parent.mkdir(parents=True,exist_ok=True)
    if stat.S_ISDIR(mode):
        target.mkdir(exist_ok=True)
    elif stat.S_ISREG(mode):
        assert nlink==1
        target.write_bytes(data)
        target.chmod(mode&0o777)
    elif stat.S_ISLNK(mode):
        links.append((target,data.rstrip(b'\0').decode()))
    else:
        print('Special node in original CPIO only:',path,rma,rmi)
    count+=1
for target,dest in links:
    target.symlink_to(dest)
print(f'newc rootfs offset={start} (0x{start:x}), end={start+p} exclusive, entries={count}, symlinks={len(links)}')
(W/'original.cpio').write_bytes(a[:p])
