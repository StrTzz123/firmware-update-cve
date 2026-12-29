"""Extract the ordered BDCO RAR members without trusting archive paths."""
from pathlib import Path
import struct, subprocess, hashlib, zlib
source=Path('sample.fw').read_bytes()
assert source[:4]==b'BDCO'
work=Path('_work')
pieces=work/'chunks'
pieces.mkdir()
expanded=work/'unpacked'
expanded.mkdir()
size,off=struct.unpack_from('>II',source,16)
stop=off+size
print(f"BDCO file_size={len(source)} payload={off:#x}..{stop:#x} (exclusive) compressed={size}")
print('header words @0x08,0x0c:',*(hex(x) for x in struct.unpack_from('>II',source,8)))
(work/'header.bin').write_bytes(source[:off])
i=0
with (expanded/'image.bin').open('wb') as f:
 while off<stop:
    n=struct.unpack_from('>I',source,48+4*i)[0]
    a=source[off:off+n]
    assert n and a.startswith(b'Rar!\x1a\x07\x00') and a[52:57]==b'.temp'
    fn=pieces/f'{i:02}.rar'
    fn.write_bytes(a)
    raw=subprocess.check_output(['7z','x','-so',str(fn),'.temp'],stdin=subprocess.DEVNULL)
    length=struct.unpack_from('<I',a,31)[0]
    crc=struct.unpack_from('<I',a,36)[0]
    assert len(raw)==length and zlib.crc32(raw)==crc
    print(f"{fn} @0x{off:08x} rar_bytes={n:6} member=.temp raw_bytes={len(raw):6} raw_offset=0x{f.tell():08x} CRC32={crc:08x} OK")
    f.write(raw)
    i+=1
    off+=n
assert off==stop
(work/'tail.bin').write_bytes(source[off:])
print(f'archives={i} tail.bin={len(source)-off} bytes')
print('image.bin sha256',hashlib.sha256((expanded/'image.bin').read_bytes()).hexdigest())
