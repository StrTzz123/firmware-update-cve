import sys, struct
import capstone as c
b=open("extracted/application.bin","rb").read()
base=0x08010000
a=int(sys.argv[1],16); n=int(sys.argv[2],16)
d=c.Cs(c.CS_ARCH_ARM,c.CS_MODE_THUMB|c.CS_MODE_MCLASS); d.detail=True
for i in d.disasm(b[a-base:a-base+n],a):
    desc=""
    try:
        if '[pc' in i.op_str:
            addr=((i.address+4)&~3)+i.operands[-1].mem.disp
            v=struct.unpack_from('<I',b,addr-base)[0]
            desc='  ; [%08x]=%08x'%(addr,v)
            if 0x08010000<=v<0x08010000+len(b):
                s=b[v-base:v-base+60].split(b'\0')[0]
                if all(32<=x<127 for x in s) and len(s)>2: desc+=' %r'%s
        if i.mnemonic.startswith('b') or i.mnemonic in('bl','blx','cbz','cbnz'):
            pass
        if i.mnemonic=='adr':
            addr=(i.address+4&~3)+i.operands[1].imm
            desc='  ; %08x %r'%(addr,b[addr-base:addr-base+60].split(b'\0')[0])
    except Exception as e: desc='  ; ?'+str(e)
    print("%08x  %-8s %-30s%s"%(i.address,i.mnemonic,i.op_str,desc))
