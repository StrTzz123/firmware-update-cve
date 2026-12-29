#!/usr/bin/env python3
"""Print printable strings of a section-less big-endian MIPS ELF with file offset and vaddr.
usage: python3 -I elfstrings.py <elf> [minlen]"""
import sys,re,struct
b=open(sys.argv[1],'rb').read()
minlen=int(sys.argv[2]) if len(sys.argv)>2 else 4
print('size',len(b))
e_phoff,=struct.unpack_from('>I',b,0x1c); e_phentsize,e_phnum=struct.unpack_from('>HH',b,0x2a)
e_entry,=struct.unpack_from('>I',b,0x18)
print('entry=%#x'%e_entry)
segs=[]
for i in range(e_phnum):
    p_type,p_offset,p_vaddr,p_paddr,p_filesz,p_memsz,p_flags,p_align=struct.unpack_from('>8I',b,e_phoff+i*e_phentsize)
    segs.append((p_type,p_offset,p_vaddr,p_filesz))
    print('PH type=%x off=%#x vaddr=%#x filesz=%#x'%(p_type,p_offset,p_vaddr,p_filesz))
def v(o):
    for t,off,va,sz in segs:
        if t==1 and off<=o<off+sz: return va+(o-off)
for m in re.finditer(rb'[\x20-\x7e]{%d,}'%minlen,b):
    va=v(m.start())
    print('%#08x va=%-10s %r'%(m.start(),('%#x'%va) if va else '-',m.group().decode()))
