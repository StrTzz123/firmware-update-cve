"""Extract the two RFS1 volumes, MIPS image and backup resources for this sample."""
from pathlib import Path
import struct, os, lzma, gzip, hashlib, collections, subprocess, io, tarfile
import capstone as cs
W=Path(os.environ["W"])
source=Path('sample.fw').read_bytes()
assert hashlib.sha256(source).hexdigest()=='c2497b44cd269e9f44ec5dc514e49866355354cac0136e84f45c7325195b0dc1'
def u32(data,offset):
    return struct.unpack_from('>I',data,offset)[0]
def unpack_lz(blob):
    assert blob[:4] in (b'3P\x00\x05',b'3Q\x00\x05')
    n,raw_size=struct.unpack_from('>II',blob,12)
    assert len(blob)==92+n and blob[92:97]==b'\x5d\x00\x00\x10\x00'
    lz=lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=[dict(id=lzma.FILTER_LZMA1,dict_size=1<<20,lc=3,lp=0,pb=2)])
    data=lz.decompress(blob[97:],max_length=raw_size or 32*1024*1024)
    assert len(data)<32*1024*1024 and (raw_size==0 or len(data)==raw_size)
    return data
def write(rel,blob):
    dest=W/rel
    assert W in dest.resolve().parents
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as f: f.write(blob)
def rfs(volume,root):
    assert volume[:4]==b'RFS1'
    visited=set()
    stats=collections.Counter()
    print('\nRFS1',root,len(volume),'bytes. All offsets below are relative to the RFS1 header.')
    print('   inode    data      size  path   [expanded size]')
    def walk(pos,rel):
        assert pos not in visited and pos+36<=len(volume)
        visited.add(pos)
        size,mode=struct.unpack_from('>IH',volume,pos)
        start=pos+36
        end=start+size
        assert end<=len(volume)
        name=Path(root)/rel
        print(f'{pos:#09x} {start:#09x} {size:8d}  {name}',end='')
        if mode==0x41ff:
            print('/')
            stats['dirs']+=1
            idx=start
            while idx+6<=end:
                off,ty,n=struct.unpack_from('>IBB',volume,idx)
                assert n and idx+6+n<=end
                part=volume[idx+6:idx+6+n].decode('ascii')
                idx=(idx+6+n+3)&~3
                if part in ('.','..'): continue
                assert '/' not in part and '\x00' not in part
                walk(off,rel/part)
            assert idx<=end and not any(volume[idx:end])
            return
        assert mode==0x81b6
        data=volume[start:end]
        write(name,data)
        stats['files']+=1
        if data.startswith(b'\x7fELF'): stats['ELF']+=1
        expanded=None
        if name.suffix=='.lz':
            expanded=unpack_lz(data)
        elif name.suffix=='.gz':
            if data[:2]==b'\x11\x11' and name.name=='etc.tar.gz':
                # Only count archive entries. Do not extract nested certificate material.
                tar=gzip.decompress(b'\x1f\x8b'+data[2:])
                with tarfile.open(fileobj=io.BytesIO(tar),mode='r:') as tf:
                    print(f'  [inner tar, {len(tf.getmembers())} entries; original retained as-is]',end='')
            else: expanded=gzip.decompress(data)
        if expanded is not None:
            write(Path('expanded')/name.with_suffix(''),expanded)
            print(f'  [{len(expanded)} bytes]',end='')
            stats['expanded']+=1
            if expanded.startswith(b'\x7fELF'): stats['ELF']+=1
        print()
    walk(4,Path())
    print('files=%d dirs=%d expanded=%d ELF=%d'%(stats['files'],stats['dirs'],stats['expanded'],stats['ELF']))
print('sample.fw',len(source),'bytes, SHA256',hashlib.sha256(source).hexdigest())
print('0x32',source[0x32:0x42].decode('ascii'))
assert source[0x38:0x3c]==b'MIMG'
p=0x42
for ix,(tag,root) in enumerate([('RFS_HTML','rootfs'),('RFS_FONT','font')]):
    if ix: p+=1
    length=u32(source,p)
    tagname=source[p+4:p+16].strip().decode('ascii')
    assert tagname==tag and length==32+u32(source,p+16)
    end=p+4+length
    print(f'\n{tag}: header={p:#x}, RFS1=[{p+36:#x},{end:#x})')
    rfs(source[p+36:end],root)
    p=end
for name in ['image.z','backup.mmiset']:
    if name=='backup.mmiset':
        assert u32(source,p)==len(source)-p-4
        p+=4
    assert source[p+20:p+84].split(b'\0')[0]==name.encode()
    size=u32(source,p+12)
    end=p+92+size
    print(f'\n{name}: header={p:#x} compressed=[{p+92:#x},{end:#x}) size={size} declared raw length={u32(source,p+16)}')
    raw=unpack_lz(source[p:end])
    print('decoded length',len(raw),'sha256',hashlib.sha256(raw).hexdigest())
    if name=='image.z':
        write('image.bin',raw)
        print('No declared output length for image.z; used exactly the stated compressed length. No ELF magic:',b'\x7fELF' not in raw)
    else:
        write('backup.rfs',raw)
        rfs(raw,'backup')
    p=end
assert p==len(source)
print('\nMain program, device label and boot architecture evidence')
for cmd in [['file','sample.fw','_work/image.bin'],['readelf','-h','_work/image.bin']]:
    proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    print('$',' '.join(cmd),'\n'+proc.stdout.decode(errors='replace'),f'rc={proc.returncode}')
print((W/'rootfs/device.txt').read_text().strip().splitlines()[:2])
data=(W/'image.bin').read_bytes()
for marker in [b'VxWorks5.5.1',b'platform: vxworks-mips32sfgnube',b'BCM91190',b'bcm91190_bsp',b'bcm1101SioDevInit',b'I/F x BRCM END Driver']:
    print(f'{data.index(marker):#010x}  {marker.decode()}')
print('MIPS32 big-endian boot code; candidate KSEG0 entry=0x80004000, RAM offset=0x4000')
md=cs.Cs(cs.CS_ARCH_MIPS,cs.CS_MODE_MIPS32|cs.CS_MODE_BIG_ENDIAN)
for off,n in [(0,156),(0xa230-0x4000,32),(0xa4a0-0x4000,32),(0xed04-0x4000,32)]:
    for ins in md.disasm(data[off:off+n],0x80004000+off):
        print(f'{off+ins.address-(0x80004000+off):#010x}  {ins.address:08x}  {ins.bytes.hex()}  {ins.mnemonic:8} {ins.op_str}')
