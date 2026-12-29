#!/usr/bin/env python3
from pathlib import Path
import capstone as cs,sys
rom=Path('_work/ppc/rom')
md=cs.Cs(cs.CS_ARCH_PPC,cs.CS_MODE_32|cs.CS_MODE_BIG_ENDIAN)
md.skipdata=True
name,base,*spans=sys.argv[1:]
data=(rom/name).read_bytes()
base=int(base,16)
for s in spans:
    addr,size=[int(t,16) for t in s.split('+')]
    i=addr-base
    for ip,n,k,ops in md.disasm_lite(data[i:i+size],addr):
        print(f'{ip:08x} {k:10} {ops}')
