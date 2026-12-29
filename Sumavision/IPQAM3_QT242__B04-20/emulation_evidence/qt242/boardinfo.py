"""Examine board I/O constants and the startup sequence from .text in the QT242 module."""
from capstone import *
import os,sys,struct
from pathlib import Path
buf=Path(os.environ["APP"]).read_bytes()[0x38:0x2110c4]
for j in sys.argv[1:]:
 start,end=[int(t,16) for t in j.split(':')]
 for i in Cs(CS_ARCH_ARM,CS_MODE_ARM).disasm(buf[start:end],start):
  s=''
  if i.mnemonic.startswith('ldr') and '[pc,' in i.op_str:
   a=i.address+8+int(i.op_str.split('#')[-1][:-1],0)
   s=' -> '+hex(struct.unpack_from('<I',buf,a)[0])
  print('%06x  %-7s'%(i.address,i.mnemonic),i.op_str,s)
