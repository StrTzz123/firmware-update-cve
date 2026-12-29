import capstone as c,sys
d=c.Cs(c.CS_ARCH_ARM,c.CS_MODE_ARM)
d.skipdata=True
f=open('_work/rootfs/part1.bin','rb')
for a in sys.argv[1:]:
 ad,size=(int(s,16) for s in a.split(':'))
 f.seek(ad)
 for i in d.disasm(f.read(size),ad):
  print('%08x  %-7s %s'%(i.address,i.mnemonic,i.op_str))
