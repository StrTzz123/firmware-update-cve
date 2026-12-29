"""Reassemble BDCO payload by its big-endian length table. Run from B14-15."""
from pathlib import Path
from struct import unpack_from
import subprocess, zlib
work = Path('_work')
fw, = (work/'unzip').glob('*.bin')
data = fw.read_bytes()
assert data[:4] == b'BDCO'
load, entry, size, start = unpack_from('>4I',data,8)
print(f'{fw} size={len(data)} magic=BDCO load?={load:#x} entry?={entry:#x} packed={size:#x} offset={start:#x}')
parts = work/'rar'
parts.mkdir()
dest = work/'payload'
dest.mkdir()
(work/'header.bin').write_bytes(data[:start])
pos=start
print('index  offset      rar_bytes   file    unpacked    CRC32    image_offset')
with (dest/'firmware.bin').open('wb') as output:
    for i in range((start-48)//4):
        n, = unpack_from('>I', data, 48+4*i)
        if not n:
            break
        block = data[pos:pos+n]
        path = parts/f'{i:02}.rar'
        path.write_bytes(block)
        assert block[:7]==b'Rar!\x1a\x07\x00' and block[52:57]==b'.temp'
        length, = unpack_from('<I',block,31)
        checksum, = unpack_from('<I',block,36)
        chunk = subprocess.check_output(['7z','x','-so',str(path)])
        assert len(chunk)==length and zlib.crc32(chunk)==checksum
        print(f'{i:02d}     {pos:#09x}   {n:8d}    .temp  {len(chunk):8d}   {checksum:08x} {output.tell():#010x}')
        output.write(chunk)
        pos+=n
    print(f'RARs={i} total uncompressed={output.tell()} end={pos:#x} trailing bytes={len(data)-pos}')
assert pos==start+size
(work/'tail.bin').write_bytes(data[pos:])
