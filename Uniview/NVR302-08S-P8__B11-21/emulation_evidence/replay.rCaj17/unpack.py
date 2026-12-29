"""Read this NVR bundle's component table and unpack its 2K+64 YAFFS2 images."""
import os,struct,hashlib
from collections import defaultdict
from pathlib import Path

def safe_name(raw):
    s=raw.split(b'\0')[0].decode()
    if not s or s in ('.','..') or '/' in s: raise ValueError(s)
    return s

def yaffs(buf,base):
    assert buf.startswith(b'YFSS!V10') and len(buf)%2112==0
    base.mkdir()
    paths={1:base}
    heads={}
    parts=defaultdict(dict)
    for k in range(0,len(buf),2112):
        seq,obj,chunk,n=struct.unpack_from('<4I',buf,k+2050)
        if seq==0xffffffff: continue
        if chunk==0:
            heads[obj]=buf[k:k+512]
        else:
            assert 0 < n <= 2048 and chunk not in parts[obj]
            parts[obj][chunk]=buf[k:k+n]
    for obj,h in sorted(heads.items()):
        if obj==1: continue
        typ,parent=struct.unpack_from('<II',h)
        p=paths[parent]/safe_name(h[10:266])
        mode=struct.unpack_from('<I',h,268)[0]&0o777
        detail=''
        if typ==3:
            p.mkdir()
            paths[obj]=p
        elif typ==1:
            size=struct.unpack_from('<I',h,292)[0]
            data=b''.join(parts[obj][i] for i in sorted(parts[obj]))
            assert size==len(data),(p,size,len(data))
            with p.open('xb') as f: f.write(data)
            p.chmod(mode|0o400)
            detail=f'{size} bytes, SHA256 {hashlib.sha256(data).hexdigest()}'
        elif typ==2:
            target=h[300:460].split(b'\0')[0].decode()
            p.symlink_to(target)
            detail='-> '+target
        elif typ==5:
            detail='device node (guest only)'
        else: raise ValueError((p,typ))
        print(f'  {obj} {typ} {mode:04o} {p} {detail}')
for tag in ['latest','transition']:
    root=Path('_work')/tag
    d=(root/'Program.bin').read_bytes()
    print('\n',tag,d[:128].split(b'\0')[0].decode())
    for i in range(struct.unpack_from('<I',d,2048)[0]):
        raw,size,offset,flash,_=struct.unpack_from('<128sIIII',d,2052+i*144)
        name=safe_name(raw)
        print(f'{name:<28} offset={offset} size={size} flash_field={flash:#x}')
        if not size: continue
        data=d[offset:offset+size]
        assert len(data)==size
        (root/name).write_bytes(data)
        if name in ['program.img','activex.img']: yaffs(data,root/name[:-4])
