"""Rebuild Wenge controller address ranges from the big-endian download table."""
import hashlib, re, struct, sys, zlib
from pathlib import Path
import capstone as cs
root = Path('_work/ppc/rom')
root.mkdir(exist_ok=False)
a = Path('_work/ppc/zip/D136CP_XC_350221_171006.bin').read_bytes()
def u(p): return struct.unpack_from('>I',a,p)[0]
def save(name,data):
    (root/name).write_bytes(data)
    print(f"{name:28s} {len(data):10d} sha256={hashlib.sha256(data).hexdigest()}")
p=0x314
for i in range(1,u(0x88)+1):
    assert a[p:p+16]==b'DOWNLOAD DATA   '
    tag=a[p+32:p+64].replace(b'\0',b'').decode('ascii').strip()
    length,nxt=u(p+64),u(p+68)
    off=p+(0xe8 if i==1 else 0x58)
    assert (nxt or len(a)-19)==off+length
    print(f'component {i:2d} header={p:#010x} data={off:#010x} end={off+length:#010x} {tag}')
    save(f"component-{i:02d}.bin",a[off:off+length])
    p=nxt
assert p==0
print('\nController address / size / offset relative to first DOWNLOAD DATA / absolute file offset')
blocks={}
for t in (0x368,0x374,0x380,0x3b4,0x3c0,0x3e4,0x3f0):
    addr,size,rel=struct.unpack_from('>III',a,t)
    pos=rel+0x314
    print(f'table {t:#x}: {addr:08x} {size:08x} {rel:08x} {pos:08x}')
    assert len(a[pos:pos+size])==size
    if t==0x3b4:
        save('metadata-ffe80000.bin',a[pos:pos+size])
        continue
    blocks.setdefault(addr,a[pos:pos+size])
    if addr in [0xffe80000,0xfff00000]:
        save(f'rom-{addr:08x}.bin',blocks[addr])
low=blocks[0xf8000000]
high=blocks[0xfba80000]
assert len(low)==0x3a80000
flash=low+high
save('flash-f8000000.bin',flash)
def inflate(name,src,start,wbits):
    dec=zlib.decompressobj(wbits)
    data=dec.decompress(memoryview(src)[start:])
    assert dec.eof
    print(f'{name} compressed={len(src)-len(dec.unused_data)-start:#x} start={start:#x} integrity=OK')
    save(name,data)
    return data
mini=inflate('vx-small.raw',a,0x41d,15)
entry,size=struct.unpack_from('>II',a,0x5841c88)
assert entry==0xfbad6614 and size==0x16ce1de
print(f'Controller gzip at file 0x673b04, flash {entry:#x}')
main=inflate('vx-main.raw',flash,entry-0xf8000000,31)
assert len(flash)-2-(entry-0xf8000000)==size
print('\nResource offsets below are relative to flash-f8000000.bin')
n=0
for m in re.finditer(b'\x1f\x8b\x08\x00\0\0\0\0\0\x03|\x78[\x01\x5e\x9c\xda]',flash[:entry-0xf8000000]):
    j=m.start()
    try:
        probe=zlib.decompressobj(47)
        part=probe.decompress(flash[j:j+1024])
        if probe.eof or len(part)<16:continue
        dec=zlib.decompressobj(47)
        data=dec.decompress(memoryview(flash)[j:])
    except zlib.error:
        continue
    if dec.eof and len(data)>4096:
        print(f'flash {0xf8000000+j:08x} compressed={len(flash)-len(dec.unused_data)-j:#x} integrity=OK header={data[:8]!r}')
        save(f'resource-{j:08x}.bin',data)
        n+=1
print(f'Resources >4KiB: {n}')
print('\nSignature counts (candidate indicators only)')
for label,blob in [('bin',a),('small',mini),('main',main),('flash',flash)]:
    print(label,{s.decode('latin1'):blob.count(s) for s in [b'\x7fELF',b'hsqs',b'sqsh',b'070701',b'Linux version ',b'UBI#',b'-rom1fs-',b'ustar',b'VxWorks 6.3',b'PPC440',b'WIND version 2.9']})
print('\nPPC32 BE disassembly (Capstone, assumed runtime base 0x10000)')
md=cs.Cs(cs.CS_ARCH_PPC, cs.CS_MODE_32|cs.CS_MODE_BIG_ENDIAN)
md.skipdata=True
for label,blob,base,offset,length in [('small',mini,65536,0,128),('main',main,65536,0,128),('main',main,65536,0x1e0,36),('main',main,65536,0x9370,116),('main',main,65536,0x8e28,84),('ROM reset (top mirror)',blocks[0xfff00000],0xfff80000,0x7fffc,4)]:
    print(label)
    for ip,sz,mn,ops in md.disasm_lite(blob[offset:offset+length],base+offset):
        print(f'{ip:08x} {mn} {ops}')
print('main @ file offset 0x1de1b60, referenced as 0x1df1b60:',main[0x1de1b60:0x1de1b80])
print('main load end at 0x10000 + size =',hex(len(main)+0x10000))
print('\nVxWorks ROMFS in vx-main.raw')
fs=Path('_work/ppc/romfs')
fs.mkdir()
rfs=main.index(b'RFS1\x00\x00\x00\x48\x41\xed')
p=rfs+40
end=p+struct.unpack_from('>I',main,rfs+4)[0]
print(f'RFS1 at {rfs:#x}, directory {p:#x}..{end:#x}')
while p<end:
    off,kind,nlen=struct.unpack_from('>IBB',main,p)
    if not off:break
    fname=main[p+6:p+6+nlen].decode('ascii')
    p+=(6+nlen+3)&~3
    if fname in ('.','..'):continue
    assert fname in ('librtp.so.0','libc.so.1','Ant.vxe')
    head=rfs+off
    size=struct.unpack_from('>I',main,head)[0]
    data=main[head+36:head+36+size]
    assert data[:4]==b'\x7fELF' and len(data)==size
    (fs/fname).write_bytes(data)
    print(f'{fname} at {head+36:#x} size={size} {hashlib.sha256(data).hexdigest()}')
assert len(list(fs.iterdir()))==3
for p in (0x31b1f30,0x331d3d7):
    shoff=struct.unpack_from('>I',main,p+32)[0]
    ent,count=struct.unpack_from('>HH',main,p+46)
    size=shoff+ent*count
    assert main[p:p+7]==b'\x7fELF\x01\x02\x01' and p+size<=len(main)
    save(f'embedded-{p:08x}.o',main[p:p+size])
