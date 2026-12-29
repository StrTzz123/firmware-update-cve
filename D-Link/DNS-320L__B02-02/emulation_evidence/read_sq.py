"""Unpack this sample's SquashFS v4 with 5-byte LZMA1 filter headers."""
from pathlib import Path
from functools import lru_cache
from struct import unpack_from
import lzma, os, collections
s=Path('_work/root.sqfs').read_bytes()
def u(fmt,data,pos=0):
    return unpack_from('<'+fmt,data,pos)
magic,ninodes,_,bs,nfr,codec,_,_,_,major,minor,root,used,_,_,it,dt,ft,_=u('5I6H8Q',s)
assert magic==0x73717368 and (major,minor,codec)==(4,0,2) and bs==131072 and used<=len(s)
def decode(pos,size,flag,limit):
    raw=s[pos:pos+(size & (flag-1))]
    if size & flag: return raw
    p,dic=u('BI',raw)
    assert dic<=1<<25
    f=dict(id=lzma.FILTER_LZMA1,dict_size=dic,lc=p%9,lp=p//9%5,pb=p//45)
    dec=lzma.LZMADecompressor(lzma.FORMAT_RAW,filters=[f])
    b=dec.decompress(raw[5:],max_length=limit+1)
    assert len(b)<=limit and dec.eof
    return b
@lru_cache(None)
def meta(pos):
    n,=u('H',s,pos)
    return decode(pos+2,n,32768,8192),pos+2+(n&32767)
def read(base,block,off,n):
    a,pos=meta(base+block)
    while len(a)<off+n:
        b,pos=meta(pos)
        a+=b
    return a[off:off+n]
@lru_cache(270)
def fragment(i):
    assert i<nfr
    ptr,=u('Q',s,ft+8*(i//512))
    off,n,_=u('QII',meta(ptr)[0],16*(i%512))
    return decode(off,n,1<<24,bs)
seen={}
types=collections.Counter()
def extract(path,ref):
    def data(n):
        return read(it,ref>>16,ref&65535,n)
    kind,mode,uid,gid,stamp,ino=u('4H2I',data(16))
    if ino in seen:
        assert kind in (2,9)
        os.link(seen[ino],path,follow_symlinks=False)
        return
    seen[ino]=path
    types[kind]+=1
    if kind in (1,8):
        path.mkdir()
        if kind==1:
            blk,_,size,off,_=u('IIHHI',data(32),16)
        else:
            _,size,blk,_,_,off,_=u('IIIIHHI',data(40),16)
        d=read(dt,blk,off,size-3)
        j=0
        while j<len(d):
            cnt,block,_=u('III',d,j)
            j+=12
            assert cnt<256
            for _ in range(cnt+1):
                o,_,_,n=u('HhHH',d,j)
                j+=8
                name=os.fsdecode(d[j:j+n+1])
                j+=n+1
                assert name not in ('','.','..') and '/' not in name and '\x00' not in name
                extract(path/name,(block<<16)+o)
        assert j==len(d)
    elif kind in (2,9):
        if kind==2:
            pos,frag,off,size=u('4I',data(32),16)
            hdr=32
        else:
            pos,size,_,_,frag,off,_=u('QQQIIII',data(56),16)
            hdr=56
        has_frag=frag!=0xffffffff
        count=size//bs if has_frag else (size+bs-1)//bs
        assert size<1<<28
        with path.open('xb') as f:
            for n in u(str(count)+'I',data(hdr+4*count),hdr):
                length=min(bs,size-f.tell())
                b=decode(pos,n,1<<24,bs) if n else bytes(length)
                assert len(b)==length
                f.write(b)
                pos+=n&0xffffff
            if has_frag: f.write(fragment(frag)[off:off+size%bs])
            assert f.tell()==size
    elif kind in (3,10):
        _,length=u('II',data(24),16)
        os.symlink(os.fsdecode(data(24+length)[24:]),path)
        return
    else:
        raise ValueError((path,kind))
    path.chmod(mode & 0o777)
    os.utime(path,(stamp,stamp))
extract(Path('_work/sq'),root)
print('Unique inodes',len(seen),'expected',ninodes,'types',types)
assert len(seen)==ninodes
