"""Extract this MRFS v2 bundle and its FIT payloads. Check offsets and cpio paths."""
import lzma, struct, zlib, hashlib, stat, subprocess, re
from pathlib import Path
import os
W=Path(os.environ['W'])
def fit(data):
    magic,sz,p,strings=struct.unpack_from('>4I',data)
    assert magic==0xd00dfeed and sz==len(data)
    stack=[]
    while p < strings:
        tag,=struct.unpack_from('>I',data,p)
        p+=4
        if tag==1:
            end=data.index(0,p)
            stack.append(data[p:end].decode())
            p=(end+4)&~3
        elif tag==2:
            stack.pop()
        elif tag==3:
            n,idx=struct.unpack_from('>II',data,p)
            idx+=strings
            key=data[idx:data.index(0,idx)].decode()
            p+=8
            yield '/'.join(stack),key,data[p:p+n],p
            p=(p+n+3)&~3
        elif tag==9: break
        else: assert tag==4
def check_names(c):
    i=0
    entries={}
    while True:
        assert c[i:i+6]==b'070701'
        h=[int(c[j:j+8],16) for j in range(i+6,i+110,8)]
        n=c[i+110:i+109+h[11]].decode()
        if n=='TRAILER!!!': break
        path=Path(n)
        assert not path.is_absolute() and '..' not in path.parts and path not in entries
        entries[path]=h[1]
        i=(((i+110+h[11]+3)&~3)+h[6]+3)&~3
    for path in entries:
        assert all(not stat.S_ISLNK(entries.get(parent,0)) for parent in path.parents)
    print('CPIO entries:',len(entries),'Device nodes (archive only):',
          [str(p) for p,m in entries.items() if stat.S_ISCHR(m) or stat.S_ISBLK(m)])
for rev in 'cde':
    f=W/f'ultra_stream_hdmi_rev_{rev}_1_5_372.mwf'
    b=f.read_bytes()
    assert b[:4]==b'MRFS' and struct.unpack_from('<II',b,8)==(2,5)
    print('\n===',f, '===')
    dest=W/rev
    dest.mkdir()
    for j in range(5):
        name,off,n,checksum,expanded=struct.unpack_from('<32sIIII',b,48+64*j)
        name=name.rstrip(b'\0').decode()
        assert name in ['layout.ini','mode1.ini','mode2.ini','uboot','itb.normal']
        chunk=b[off:off+n]
        assert len(chunk)==n and zlib.crc32(chunk)==checksum
        print(name,hex(off),n,'crc32=%08x OK'%checksum)
        if expanded:
            chunk=zlib.decompress(chunk)
            assert len(chunk)==expanded
            if name=='layout.ini' or rev=='e': print(chunk.decode(errors='replace'))
        (dest/name).write_bytes(chunk)
        if name!='itb.normal': continue
        for node,k,x,p in fit(chunk):
            if k=='data':
                label=node.split('/')[-1]
                assert re.fullmatch(r'[a-z0-9]+@[0-9]+',label)
                print(node,k,'MWF offset',hex(off+p),len(x),hashlib.sha256(x).hexdigest())
                (dest/label).write_bytes(x)
            else: print(node,k,repr(x))
    c=lzma.decompress((dest/'ramdisk@1').read_bytes())
    check_names(c)
    print('ramdisk.cpio',len(c),hashlib.sha256(c).hexdigest())
    (dest/'ramdisk.cpio').write_bytes(c)
    root=dest/'rootfs'
    root.mkdir()
    print('Archive listing (modes and ownership before extraction)',flush=True)
    subprocess.run(['cpio','--quiet','-itv','--numeric-uid-gid'],input=c,check=True)
    # Keep device nodes in the original guest archive only.
    subprocess.run(['cpio','-idm','--no-absolute-filenames','--no-preserve-owner',
                    '-f','dev/*','./dev/*'],cwd=root,input=c,check=True)
