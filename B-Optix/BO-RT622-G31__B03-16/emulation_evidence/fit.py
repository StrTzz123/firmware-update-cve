"""Read the firmware FIT and optionally set only the QEMU DT root model."""
from pathlib import Path
import sys, struct, lzma, gzip, hashlib
W=Path('_work')
def props(buf):
    magic,size,i,strings=struct.unpack_from('>4I',buf)
    assert magic==0xd00dfeed and size<=len(buf)
    path=[]
    while i<size:
        tag,=struct.unpack_from('>I',buf,i)
        i+=4
        if tag==1:
            end=buf.index(0,i)
            path.append(bytes(buf[i:end]).decode())
            i=(end+4)&~3
        elif tag==2: path.pop()
        elif tag==3:
            length,n=struct.unpack_from('>II',buf,i)
            i+=8
            key=bytes(buf[strings+n:buf.index(0,strings+n)]).decode()
            yield '/'.join(path),key,bytes(buf[i:i+length]),i
            i=(i+length+3)&~3
        elif tag==4: continue
        elif tag==9: return
        else: raise ValueError(tag)
def main():
    if len(sys.argv)>1:
        buf=bytearray((W/'virt.dtb').read_bytes())
        for path,key,val,pos in props(buf):
            if not path and key=='model':
                model=(W/'model').read_bytes()
                assert len(model)<=len(val)
                print('QEMU model',val,'=>',model)
                buf[pos:pos+len(val)]=model.ljust(len(val),b'\0')
                # Trim dumpdtb's padding before QEMU grows the tree for -append.
                import ctypes
                raw=ctypes.create_string_buffer(bytes(buf))
                assert ctypes.CDLL('libfdt.so.1').fdt_pack(raw)==0
                size=struct.unpack_from('>I',raw,4)[0]
                print('packed FDT',len(buf),'->',size)
                (W/'board.dtb').write_bytes(raw.raw[:size])
                return
        raise ValueError('no model')
    data=(W/'sysupgrade-bo-rt622-g31/kernel').read_bytes()
    table={}
    for path,key,val,pos in props(data):
        table[path,key]=val
        print(path,key,repr(val) if len(val)<160 else f'{len(val)} bytes @ {pos:#x}')
    for path in ('/images/kernel@1','/images/fdt@1'):
        blob=table[path,'data']
        sha1=hashlib.sha1(blob).digest()
        print(path,'SHA1',sha1.hex())
        assert sha1==table[path+'/hash@2','value']
        comp=table[path,'compression'].rstrip(b'\0')
        raw={b'none':lambda x:x,b'lzma':lzma.decompress,b'gzip':gzip.decompress}[comp](blob)
        if 'kernel' in path:
            (W/'stock.Image').write_bytes(raw)
            print('kernel unpacked',len(raw),'bytes',raw[56:60])
        else:
            for p,k,v,o in props(raw):
                if (not p and k in ['model','compatible']) or (p=='/chosen' and k in ['bootargs','stdout-path']): print('FDT',p,k,v)
                if not p and k=='model': (W/'model').write_bytes(v)
if __name__=='__main__': main()
