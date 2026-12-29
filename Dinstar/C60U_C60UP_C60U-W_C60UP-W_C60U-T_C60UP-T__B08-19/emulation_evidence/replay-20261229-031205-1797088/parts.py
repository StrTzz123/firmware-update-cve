"""Carve the six length-delimited TAPR records. Do not run firmware programs here."""
from pathlib import Path
import struct,lzma,hashlib,subprocess
data=Path('sample.fw').read_bytes()
d=Path('_work/parts')
d.mkdir(exist_ok=True)
pos=404
print('=== TAPR records (little endian) ===')
for n,kind in enumerate(('boot','kernel','root.sqfs','oem.jffs2','images','tail.elf')):
    header=140+44*n
    assert data[header:header+4]==b'TAPR'
    size,field,ofs=struct.unpack_from('<III',data,header+32)
    assert ofs==pos and ofs+size<=len(data)
    buf=data[ofs:ofs+size]
    pos+=size
    name=d/kind
    name.write_bytes(buf)
    print(f'{n+1} {kind:12} offset={ofs:9} (0x{ofs:08x}) size={size:8} sha256={hashlib.sha256(buf).hexdigest()}',flush=True)
    subprocess.run(['file',name],check=True)
    if kind in ('boot','kernel'):
        off=buf.index(bytes.fromhex('27051956'))
        length=struct.unpack_from('>I',buf,off+12)[0]
        raw=lzma.decompress(buf[off+64:off+64+length])
        rawname=d/(kind+'.raw')
        rawname.write_bytes(raw)
        print(f'uImage at {ofs+off}, payload size={length}, decompressed={len(raw)}',flush=True)
        subprocess.run(['file',rawname],check=True)
        if kind=='kernel':
            i=raw.find(b'Linux version ')
            if i>=0: print(raw[i:i+250].split(b'\x00')[0].decode('ascii','replace'),flush=True)
    if kind=='tail.elf': subprocess.run(['readelf','-h',name],check=True)
print(f'Trailing bytes after TAPR records: {len(data)-pos}')
