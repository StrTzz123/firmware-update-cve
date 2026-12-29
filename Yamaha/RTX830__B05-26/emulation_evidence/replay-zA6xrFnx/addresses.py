from pathlib import Path
import re,struct,collections
for name in ['part1','part3']:
 data=Path('_work/rootfs',name+'.bin').read_bytes()
 print(name,'A32 LDR literal references to aligned strings, ranked by link base')
 prologs=set(m.start() for m in re.finditer(b'\x0d\xc0\xa0\xe1',data) if m.start()%4==0)
 literals={}
 for p in range(0,min(len(data)-4,0xbc3000),4):
    w=struct.unpack_from('<I',data,p)[0]
    if w&0x0fff0000!=0x059f0000: continue
    l=p+8+(w&4095)
    if l+4>len(data): continue
    a=struct.unpack_from('<I',data,l)[0]
    if a%4==0 and (0xbc0000<=a<=0x1300000 if name=='part1' else 0xf400000<=a<=0xf500000): literals.setdefault(a,p)
 scores=collections.Counter()
 links={}
 pat=re.compile(rb'[ -~]{12,100}')
 for base in (range(0x2fe00,0x30400,4) if name=='part1' else range(0xf40fe00,0xf410400,4)):
    for a,p in literals.items():
        off=a-base
        if off<1 or off>=len(data) or data[off-1]!=0: continue
        m=pat.match(data,off)
        if m:
            scores[base]+=1
            links.setdefault(base,[]).append((p,a,off,m.group()[:50]))
 print([(hex(k),v) for k,v in scores.most_common(6)])
 if scores:
    best=scores.most_common(1)[0][0]
    for p,a,off,s in links[best][:6]: print('LDR @+%08x -> %08x = file +%08x  %s'%(p,a,off,s))
 print('entry addresses in c0de4711 records matching push-frame prologues')
 funcs=[struct.unpack_from('<I',data,i.start()+8)[0] for i in re.finditer(b'\x11\x47\xde\xc0\x40\x00\x00\x00',data) if i.start()+12<len(data)]
 if funcs:
    print('records',len(funcs),'smallest',hex(min(funcs)))
    print(sorted([(sum(a-b in prologs for a in funcs),hex(b)) for b in range(0x2fe00,0x30400,4)],reverse=True)[:5])
