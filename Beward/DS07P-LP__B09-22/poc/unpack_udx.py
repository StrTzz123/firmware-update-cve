#!/usr/bin/env python3
# Extract the Beward .udx payload tables of B09-22 in the order given in readme.txt (part1, part2, part3).
# Taken unchanged from Codex's emulation run (emulation_evidence/unpack.py). Run it from a directory that
import struct, tarfile, pathlib, hashlib, os
from pathlib import Path, PurePosixPath
root=Path('_work/rootfs')
root.mkdir(exist_ok=False)
def safe(name):
    p=PurePosixPath(name)
    if p.is_absolute() or '..' in p.parts or not p.parts: raise ValueError(name)
    return p
def save(dst,data,executable):
    dst.parent.mkdir(parents=True,exist_ok=True)
    with dst.open('xb') as out: out.write(data)
    dst.chmod(0o755 if executable else 0o644)
archives=sorted(Path('_work/udx').glob('*.udx'))
assert len(archives)==3
for f in archives:
    b=f.read_bytes()
    count,total=struct.unpack_from('<II',b,16)
    assert b[:4]==b[60:64]==bytes.fromhex("78563412") and total==len(b)
    pos=64+256*count
    print('\n',f.name,count,'entries,',total,'bytes; offset, bytes, flags, path')
    for i in range(count):
        e=b[64+256*i:320+256*i]
        name=e[:128].split(b'\0')[0].decode()
        n,off,flags=struct.unpack_from('<III',e,128)
        assert off==pos and off+n<=total and name.startswith('/')
        pos+=n
        print(off,n,hex(flags),name,'' if n else '[no payload]')
        if not n: continue
        rel=safe(name[1:]); dest=root/rel
        save(dest,b[off:off+n],rel.parent.as_posix() in ('bin','sbin','usr/sbin'))
        if dest.suffix=='.tar':
            with tarfile.open(dest) as tf:
                for m in tf:
                    target=dest.parent/safe(m.name)
                    if m.isdir(): target.mkdir(parents=True,exist_ok=True)
                    elif m.isfile(): save(target,tf.extractfile(m).read(),m.mode & 0o111)
                    else: raise ValueError(m.name)
    print('unassigned trailer bytes:',total-pos)
print('\nFiles reconstructed from nonempty records and their tar members (size, path)')
for p in sorted(root.rglob('*')):
    if p.is_file(): print(p.stat().st_size, '/',p.relative_to(root),sep=' ')
