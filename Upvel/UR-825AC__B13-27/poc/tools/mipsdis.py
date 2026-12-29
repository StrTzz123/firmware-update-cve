#!/usr/bin/env python3
"""Annotated capstone disassembly of section-less big-endian MIPS-I uClibc ELFs (no cross-objdump on the server).
Resolves GOT imports (lw off($gp)) and lui/addiu string references.
usage: python3 -I mipsdis.py <elf> <start_va> <end_va>"""
import sys,struct
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_BIG_ENDIAN
b=open(sys.argv[1],'rb').read()
start=int(sys.argv[2],0); end=int(sys.argv[3],0)
e_phoff,=struct.unpack_from('>I',b,0x1c); e_phentsize,e_phnum=struct.unpack_from('>HH',b,0x2a)
segs=[];gp=None
for i in range(e_phnum):
    t,off,va,pa,fsz,msz,fl,al=struct.unpack_from('>8I',b,e_phoff+i*e_phentsize)
    segs.append((t,off,va,fsz))
    if t==0x70000000: gp,=struct.unpack_from('>I',b,off+0x14)
def o2v(o):
    for t,off,va,sz in segs:
        if t==1 and off<=o<off+sz: return va+(o-off)
def v2o(v):
    for t,off,va,sz in segs:
        if t==1 and va<=v<va+sz: return off+(v-va)
# dynamic
dyn={}
for t,off,va,fsz in segs:
    if t==2:
        i=off
        while True:
            tag,val=struct.unpack_from('>II',b,i); i+=8
            if tag==0: break
            dyn.setdefault(tag,val)
symtab=dyn.get(6); strtab=dyn.get(5); jmprel=dyn.get(23); pltrelsz=dyn.get(2); rel=dyn.get(17); relsz=dyn.get(18)
syms={}
def symname(idx):
    st_name,=struct.unpack_from('>I',b,v2o(symtab)+idx*16)
    o=v2o(strtab)+st_name
    return b[o:b.index(b'\0',o)].decode()
for tag,sz in ((jmprel,pltrelsz),(rel,relsz)):
    if not tag: continue
    for k in range(0,sz,8):
        r_off,r_info=struct.unpack_from('>II',b,v2o(tag)+k)
        syms[r_off]=symname(r_info>>8)
def cstr(v):
    o=v2o(v)
    if o is None: return None
    e=b.find(b'\0',o,o+200)
    s=b[o:e if e>=0 else o+80]
    if len(s)>=2 and all(32<=c<127 or c in (9,10) for c in s): return s.decode()
    return None
md=Cs(CS_ARCH_MIPS,CS_MODE_MIPS32|CS_MODE_BIG_ENDIAN)
# PLT stub -> import name (stub: lw t9,-0x7ff0(gp); move t7,ra; jalr t9; addiu t8,zero,IDX)
stub={}
_,_,tva,tfsz=[x for x in segs if x[0]==1][0]
_ins=list(md.disasm(b[v2o(tva+tfsz-0x1000):v2o(tva+tfsz)],tva+tfsz-0x1000))
for _k in range(3,len(_ins)):
    if _ins[_k].mnemonic=='addiu' and _ins[_k].op_str.startswith('$t8, $zero, ') and _ins[_k-1].mnemonic=='jalr':
        stub[_ins[_k-3].address]=symname(int(_ins[_k].op_str.split(', ')[2],0))
def imp(slot):
    o=v2o(slot)
    if o is None or o+4>len(b): return None
    return stub.get(struct.unpack_from('>I',b,o)[0])
slot_of={}
hi={}
for ins in md.disasm(b[v2o(start):v2o(end)],start):
    note=''
    op=ins.mnemonic; ops=ins.op_str
    try:
        rt,imm=[x.strip() for x in ops.split(',',1)]
    except ValueError:
        rt=imm=None
    if op=='lui' and rt and imm:
        hi[rt]=int(imm,0)<<16
    elif op in('addiu','lw','addu','ori') and rt and imm and '(' in imm:
        r,offr=imm.rsplit('(',1)
        if ',' not in r.strip() and op=='lw' and r.strip()=='$zero': pass
        off=r.split(',')[-1].strip(); r=r.split(',')[0].strip()
        if r.strip()=='$gp':
            a=gp+int(off,0); n=syms.get(a)
            if n: note='  ; GOT %s'%n
            else:
                s=cstr(struct.unpack_from('>I',b,v2o(a))[0]) if v2o(a) is not None and v2o(a)+4<=len(b) else None
                if s: note='  ; GOT-> %r'%s
        elif r.strip() in hi and op=='addiu':
            a=(hi[r.strip()]+int(off,0))&0xffffffff; s=cstr(a)
            note='  ; %s = %#x%s'%(rt,a,' %r'%s if s else '')
    if op in ('lw','move') :
        src=ops.split(', ')[1].strip() if ', ' in ops else None
        if op=='lw' and src and src.endswith('($gp)'):
            a=gp+int(src.split('(')[0],0); n=imp(a)
            if n: slot_of[rt]=n; note='  ; -> %s'%n
        elif op=='move' and src in slot_of:
            slot_of[rt]=slot_of[src]
    if op=='jalr' and ops in slot_of: note='  ; call %s'%slot_of[ops]
    print('%08x: %-8s %-36s%s'%(ins.address,ins.bytes.hex(),op+' '+ops,note))
