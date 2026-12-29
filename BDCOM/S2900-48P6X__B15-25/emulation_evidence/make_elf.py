"""One loadable ELF32 segment for QEMU Malta. The firmware payload is unchanged."""
import struct
from pathlib import Path
header=Path('_work/header.bin').read_bytes()
payload=Path('_work/unpacked/image.bin').read_bytes()
va,pc=struct.unpack_from('>II',header,8)
assert va==pc==0x80010000
pa=va&0x1fffffff
ident=b'\x7fELF\x01\x02\x01'+bytes(9)
eh=struct.pack('>16sHHIIIIIHHHHHH',ident,2,8,1,pc,52,0,0x50001001,52,32,1,0,0,0)
ph=struct.pack('>8I',1,0x1000,va,pa,len(payload),len(payload),7,0x1000)
path=Path('_work/boot.elf')
path.write_bytes((eh+ph).ljust(0x1000,b'\0')+payload)
assert path.read_bytes()[0x1000:]==payload
print(f'{path}: synthetic ELF wrapper; vaddr=entry={va:#010x} paddr={pa:#010x} unmodified payload={len(payload)} bytes')
