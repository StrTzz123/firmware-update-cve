#!/bin/bash
set -euo pipefail
HOME=$w/home binwalk sample.fw > "$out/binwalk.txt" 2>&1
python - <<'PY' > "$out/header.txt"
from pathlib import Path
import struct,lzma,zlib
s=Path("sample.fw").read_bytes()
magic,hcrc,tm,sz,load,start,crc=struct.unpack('>7I',s[:28])
assert magic==0x27051956 and zlib.crc32(s[:4]+bytes(4)+s[8:64])==hcrc
b=s[64:64+sz]
assert len(b)==sz and zlib.crc32(b)==crc
d=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
x=d.decompress(b,256*1024**2)
assert d.eof
print('uImage header CRC32 %08x OK, payload CRC32 %08x OK'%(hcrc,crc))
print('load=%#x entry=%#x payload=%d LZMA offset=64 uncompressed=%d unused=%d'%(load,start,sz,len(x),len(d.unused_data)))
Path('_work/linux.bin').write_bytes(x)
if d.unused_data: Path('_work/tail.bin').write_bytes(d.unused_data)
PY
HOME=$w/home binwalk "$w/linux.bin" > "$out/binwalk-kernel.txt" 2>&1
