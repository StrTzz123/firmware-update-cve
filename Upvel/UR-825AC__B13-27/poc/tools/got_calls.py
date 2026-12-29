#!/usr/bin/env python3
"""Resolve import call sites of section-less BE MIPS uClibc ELFs (needs capstone, e.g. ~/.conda/envs/iotverify).
Call pattern: `lw $rX, off($gp)` [+ `move $t9,$rX`] + `jalr $t9`. The GOT slot points at a traditional PLT stub
`lw t9,-0x7ff0(gp); move t7,ra; jalr t9; addiu t8,zero,IDX` whose IDX is the dynsym index.
usage: python3 -I got_calls.py <elf> <start_va> <end_va>"""
import sys,struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
path=sys.argv[1]; start=int(sys.argv[2],0); end=int(sys.argv[3],0)
b=open(path,'rb').read()
e_phoff,=struct.unpack_from('>I',b,0x1c); n,=struct.unpack_from('>H',b,0x2c); sz,=struct.unpack_from('>H',b,0x2a)
segs=[];gp=None
for i in range(n):
    t,off,va,pa,fsz,msz,fl,al=struct.unpack_from('>8I',b,e_phoff+i*sz); segs.append((t,off,va,fsz))
    if t==0x70000000: gp,=struct.unpack_from('>I',b,off+0x14)
def v2o(v):
    for t,off,va,s in segs:
        if t in (1,2) and va<=v<va+s: return off+(v-va)
dyn={}
for t,off,va,s in segs:
    if t==2:
        while True:
            tag,val=struct.unpack_from('>II',b,off); off+=8
            if tag==0: break
            dyn.setdefault(tag,val)
def name(idx):
    st_name,=struct.unpack_from('>I',b,v2o(dyn[6])+idx*16); o=v2o(dyn[5])+st_name
    return b[o:b.index(b'\0',o)].decode()
md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32|CS_MODE_BIG_ENDIAN)
stub={}
_,_,tva,tfsz=[x for x in segs if x[0]==1][0]
ins=list(md.disasm(b[v2o(tva+tfsz-0x1000):v2o(tva+tfsz)],tva+tfsz-0x1000))
for k in range(3,len(ins)):
    if ins[k].mnemonic=='addiu' and ins[k].op_str.startswith('$t8, $zero, ') and ins[k-1].mnemonic=='jalr':
        stub[ins[k-3].address]=name(int(ins[k].op_str.split(', ')[2],0))
reg={}; load={}
for i in md.disasm(b[v2o(start):v2o(end)],start):
    ops=[x.strip() for x in i.op_str.split(',')]
    if i.mnemonic=='lw' and len(ops)==2 and ops[1].endswith('($gp)'):
        o=v2o(gp+int(ops[1].split('(')[0],0))
        if o is not None: reg[ops[0]]=stub.get(struct.unpack_from('>I',b,o)[0]); load[ops[0]]=i.address
    elif i.mnemonic=='move' and ops[1] in reg: reg[ops[0]]=reg[ops[1]]; load[ops[0]]=load[ops[1]]
    elif i.mnemonic=='jalr' and reg.get(ops[0]):
        print('load@%08x call@%08x -> %s'%(load[ops[0]],i.address,reg[ops[0]]))
