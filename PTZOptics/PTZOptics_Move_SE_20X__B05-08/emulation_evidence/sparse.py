"""Expand Android sparse images from this package. Filesystem blocks are 4 KiB."""
from pathlib import Path
import struct
def unpack(src):
    name=src.name.split('.')[0]
    dest=Path('_work')/(name+'.img')
    with src.open('rb') as r, dest.open('wb') as w:
        magic,major,minor,h,c,block,count,n,crc=struct.unpack('<I4H4I',r.read(28))
        assert magic==0xed26ff3a and major==1 and h>=28 and c>=12 and block==4096 and count<=65536
        r.seek(h)
        for i in range(n):
            kind,_,nb,sz=struct.unpack('<HHII',r.read(c)[:12])
            size=nb*block
            assert w.tell()+size<=count*block
            if kind==0xcac1:
                assert sz==c+size
                data=r.read(size)
                assert len(data)==size
                w.write(data)
            elif kind==0xcac2:
                assert sz==c+4
                value=r.read(4)
                if value==bytes(4): w.seek(size,1)
                else: w.write(value*(size//4))
            elif kind==0xcac3:
                assert sz==c
                w.seek(size,1)
            elif kind==0xcac4:
                assert nb==0 and sz==c+4
                r.read(4)
            else: raise ValueError(hex(kind))
        assert w.tell()==block*count
        w.truncate(block*count)
        print(src, '->', dest, 'bytes', w.tell(), 'chunks', n)
for f in sorted(Path('_work').glob('*/*/*.img_s')): unpack(f)
