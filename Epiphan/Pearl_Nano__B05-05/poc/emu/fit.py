"""Read U-Boot FIT + FDT using the flattened device tree structure, big endian."""
from pathlib import Path
import os
import struct, gzip, re, zlib, hashlib
W = Path(os.environ.get('B05_WORK', '_work'))
O = Path(os.environ.get('B05_OUT', 'out'))
def u32(b): return struct.unpack('>I',b)[0]
def word(v): return struct.pack('>I',v)
def tree(b):
    assert b[:4] == word(0xd00dfeed)
    pos=u32(b[8:12])
    strings=b[u32(b[12:16]):]
    path=[]
    t={}
    while pos < len(b):
        tok=u32(b[pos:pos+4])
        pos+=4
        if tok==1:
            end=b.index(b'\0',pos)
            path.append(b[pos:end].decode())
            pos=(end+4)&~3
            t['/'.join(path)]={}
        elif tok==2:
            path.pop()
        elif tok==3:
            size,key=struct.unpack_from('>II',b,pos)
            pos+=8
            name=strings[key:strings.index(b'\0',key)].decode()
            t['/'.join(path)][name]=b[pos:pos+size]
            pos=(pos+size+3)&~3
        elif tok==4: continue
        elif tok==9: return t
        else: raise ValueError((pos,tok))
    raise ValueError('No FDT_END')
def show(t):
    for path,props in t.items():
        print(path or '/')
        for k,d in props.items():
            if k=='data': v=f'{len(d)} bytes, sha256={hashlib.sha256(d).hexdigest()}'
            elif d and d[-1]==0 and all(c==0 or 32<=c<127 for c in d) and any(d): v=repr(d[:-1].decode())
            else: v=d.hex(' ',4)
            print('   ',k,v)
if __name__=='__main__':
    fit=tree((W/'pkg/image.ub').read_bytes())
    show(fit)
    for node,p in fit.items():
        if 'data' not in p: continue
        d=p['data']
        if p.get('compression') == b'gzip\x00': d=gzip.decompress(d)
        if p['type']==b'kernel\0':
            (W/'Image').write_bytes(d)
            print(re.search(rb'Linux version [^\x00\n]+',d)[0].decode())
            pos=d.index(b'IKCFG_ST')+8
            (O/'kernel.config').write_bytes(gzip.decompress(d[pos:d.index(b'IKCFG_ED',pos)]))
        elif p['type']==b'flat_dt\0':
            (W/'original.dtb').write_bytes(d)
            print('dtb:',tree(d)[''].get('model'))
        elif p['type']==b'ramdisk\0':
            (W/'ramdisk').write_bytes(d)
    for m in re.finditer(b'\x1f\x8b\x08',(W/'Image').read_bytes()):
        try:
            data=zlib.decompress((W/'Image').read_bytes()[m.start():],31)
        except zlib.error: continue
        if data.startswith(b'07070'):
            (W/'builtin.cpio').write_bytes(data)
            break
    assert (W/'builtin.cpio').is_file()
