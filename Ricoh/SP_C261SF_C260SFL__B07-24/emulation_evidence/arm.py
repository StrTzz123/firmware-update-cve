import sys,struct,capstone as c
from pathlib import Path
img=sys.argv[1]
base=0xf0800040 if img=='loader' else 0
s=(Path(__file__).resolve().parent.parent/'_work'/'images'/(img+'.bin')).read_bytes()
md=c.Cs(c.CS_ARCH_ARM,c.CS_MODE_ARM);md.skipdata=True
for x in sys.argv[2:]:
 pc,n=[int(v,16) for v in x.split(':')]
 for i in md.disasm(s[pc-base:pc-base+n],pc):
    line=f'{i.address:08x} {i.mnemonic:8} {i.op_str}'
    if i.mnemonic.startswith('ldr') and '[pc, #' in i.op_str:
        a=i.address+8+int(i.op_str.split('#')[1].split(']')[0],0)-base
        if 0<=a<len(s)-4:line+=f'  ({struct.unpack_from("<I",s,a)[0]:08x})'
    print(line)
