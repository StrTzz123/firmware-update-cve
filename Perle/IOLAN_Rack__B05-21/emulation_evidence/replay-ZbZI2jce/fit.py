"""Read the embedded data properties of this U-Boot FIT. No external file references."""
from pathlib import Path
import re,struct
b=Path('sample.fw').read_bytes()
def u(i): return struct.unpack_from('>I', b, i)[0]
assert u(0)==0xd00dfeed and u(4)==len(b)
p,s=u(8),u(12)
names=[]
while p<s:
    t=u(p);p+=4
    if t==1:
        q=b.index(b'\0',p)
        names.append(b[p:q].decode());p=(q+4)&~3
    elif t==2: names.pop()
    elif t==3:
        n,a=u(p),s+u(p+4);p+=8
        key=b[a:b.index(b'\0',a)].decode()
        v=b[p:p+n]
        if key=='data':
            f=names[-1]
            assert re.fullmatch(r'[A-Za-z0-9@_-]+',f)
            Path('_work',f).write_bytes(v)
            msg=f'_work/{f} offset={p} length={n}'
        else:
            msg=v[:-1].decode() if v.endswith(b'\0') and all(32<=x<=126 for x in v[:-1]) else v[:120].hex()
        print('/'.join(names),key,msg)
        p=(p+n+3)&~3
    elif t==4: continue
    elif t==9: break
    else: raise ValueError((p,t))
