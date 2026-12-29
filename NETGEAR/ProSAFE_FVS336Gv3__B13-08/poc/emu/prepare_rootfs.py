#!/usr/bin/env python3
"""Extract the B13-08 app partition into a host directory.

usage: prepare_rootfs.py <workdir>      (workdir already holds root.cramfs = .img minus the 64-byte header)

Creates <workdir>/rootfs from the gzip initramfs that is embedded in the vendor
kernel (kernel = gzip stream at CramFS offset 0x4c; initramfs = gzip stream at
kernel offset 0x47c000) and puts the CramFS app partition under rootfs/pfrm2.0,
restoring CramFS modes and symlinks (7z only unpacks the file data).
Derived from emulation_evidence/prepare.py (Codex run)."""
import os, stat, struct, zlib, pathlib, shutil, subprocess, sys
from pathlib import Path
W=Path(sys.argv[1]).resolve()
os.chdir(W)
d=Path("root.cramfs").read_bytes()
assert d[:4]==b'\x28\xcd\x3d\x45' and len(d)==27271168
v=zlib.decompress(d[76:],31)
assert v[:4]==b'\x7fELF'
Path("vmlinux").write_bytes(v)
c=zlib.decompress(v[4702208:],31)
Path('vendor.cpio').write_bytes(c)
print("CramFS 0x40 in IMG; gzip Octeon ELF 0x4c in CramFS; gzip initramfs 0x47c000 in ELF")
if Path('platform').exists(): shutil.rmtree('platform')
subprocess.run(['7z','x','-y','-oplatform','root.cramfs'],check=True,stdout=subprocess.DEVNULL)
root=Path('rootfs')
if root.exists(): shutil.rmtree(root)
root.mkdir()
links=[]
def newfile(p):
    assert '..' not in p.parts and not p.is_absolute() and p.is_relative_to(root)
    assert p.parent.resolve().is_relative_to(root.resolve())
    assert not p.is_symlink()
pos=0
while c[pos:pos+6]==b'070701':
    nums=[int(c[pos+i:pos+i+8],16) for i in range(6,110,8)]
    mode,size,n=nums[1],nums[6],nums[11]
    name=c[pos+110:pos+110+n-1].decode().lstrip('/')
    if name=='TRAILER!!!': break
    pos=(pos+110+n+3)&~3
    data=c[pos:pos+size]
    pos=(pos+size+3)&~3
    p=root/name
    newfile(p)
    if stat.S_ISDIR(mode): p.mkdir(exist_ok=True)
    elif stat.S_ISLNK(mode): links.append((p,os.fsdecode(data))); continue
    elif stat.S_ISREG(mode): p.write_bytes(data)
    else:
        assert name.startswith('dev/')
        continue # device nodes/fifos belong in guest only
    p.chmod(mode&0o777)
assert name=='TRAILER!!!'
app=root/'pfrm2.0'
Path('platform').rename(app)
counts=[0,0]
def entry(pos,parent):
    mode,uid,s,z=struct.unpack_from('>HHII',d,pos)
    ln=(z>>26)*4
    offset=(z&0x3ffffff)*4
    size=s>>8
    name=d[pos+12:pos+12+ln].rstrip(b'\0').decode()
    assert '/' not in name and name not in ('.','..')
    p=parent/name
    newfile(p)
    counts[0]+=1
    if stat.S_ISDIR(mode):
        assert p.is_dir()
        cur=offset
        while cur<offset+size: cur=entry(cur,p)
        assert cur==offset+size
    else:
        assert p.stat().st_size==size, (p,size)
        if stat.S_ISLNK(mode):
            links.append((p,os.fsdecode(p.read_bytes())))
            p.unlink()
            counts[1]+=1
        else: assert stat.S_ISREG(mode)
    if not stat.S_ISLNK(mode): p.chmod(mode&0o777)
    return pos+12+ln
entry(64,app)
assert counts[0]==1920
for p,target in links:
    newfile(p)
    p.symlink_to(target.rstrip('\x00'))
print("CramFS inodes including root, symlinks:",counts,"total symlinks:",len(links))
