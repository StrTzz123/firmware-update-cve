#!/usr/bin/env python3
from capstone import *
import sys,struct,os
from pathlib import Path
b=(Path(os.environ["RUN"])/"rtthread.bin").read_bytes()
base=0xa0000000
def word(k):
    if 0<=k<len(b)-3:return struct.unpack_from('<I',b,k)[0]
for arg in sys.argv[1:]:
    pos,_,length=arg.partition('+')
    start=int(pos,16)&0x0fffffff
    end=start+(int(length,16) if length else 0x50)
    cs=Cs(CS_ARCH_ARM, CS_MODE_ARM)
    cs.skipdata=True
    for i in cs.disasm(b[start:end],base+start):
        s=''
        if i.mnemonic.startswith('ldr') and '[pc,' in i.op_str:
            k=i.address+8-base+int(i.op_str.split('#')[1].strip(']'),0)
            if word(k)!=None:s=f' ; {word(k):#010x}'
        print(f'{i.address:08x} {i.mnemonic:8} {i.op_str}{s}')
    print()

