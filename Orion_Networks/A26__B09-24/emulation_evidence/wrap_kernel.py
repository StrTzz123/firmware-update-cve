#!/usr/bin/env python3
"""Wrap the decompressed Linux image for the Malta -kernel ELF loader. No payload changes."""
from pathlib import Path
from struct import pack,unpack
image=next(Path('_work').glob('Orion*/*_nos.img')).read_bytes()
va,entry=unpack('>II',image[272:280])
raw=Path('_work/nos.raw').read_bytes()
assert va <= entry < va+len(raw)
elf=pack('>16sHHIIIIIHHHHHH',b'\x7fELF\x01\x02\x01',2,8,1,entry,52,0,0x50001001,52,32,1,0,0,0)
ph=pack('>8I',1,4096,va,va,len(raw),len(raw),7,4096)
Path('_work/orion.elf').write_bytes((elf+ph).ljust(4096,b'\0')+raw)
assert Path('_work/orion.elf').read_bytes()[4096:]==raw
