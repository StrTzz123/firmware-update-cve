#!/usr/bin/env python3
"""Construct an MBR with a populated ext4 /boot and an empty root partition."""
from pathlib import Path
import os,struct,shutil
w=Path(os.environ['W'])
mib=1024*1024
table=bytearray(512)
table[510:]=b'\x55\xaa'
for i,(start,size) in enumerate([(1,320),(321,256)]):
    struct.pack_into('<B3sB3sII',table,446+16*i,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',start*2048,size*2048)
with (w/'sata.raw').open('wb') as d:
    d.write(table)
    d.truncate(578*mib)
    d.seek(mib)
    with (w/'boot.ext4').open('rb') as b:
        shutil.copyfileobj(b,d,4*mib)
print('disk=sata.raw partition1=1..321 MiB ext4, partition2=321..577 MiB blank')
