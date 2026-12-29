from pathlib import Path
import struct,hashlib,os
W=Path(os.environ["W"])
d=bytearray((W/'diagnostic.bin').read_bytes())
for va in range(0x801e2200,0x8021b000,4):
    pos=va-0x80004000
    v=struct.unpack_from('>I',d,pos)[0]
    if v&0xffe0ffff!=0x3c00bafe: continue
    reg=(v>>16)&31
    for k in [4,8,12,16]:
        w=struct.unpack_from('>I',d,pos+k)[0]
        if w==0x34000c02+(reg<<21)+(reg<<16):
            print(f'{va:#010x} {v:08x} -> {v & 0xffff0000 | 0xa1fe:08x}  [+{k} ORI {w:08x}]')
            d[pos+2:pos+4]=bytes.fromhex('a1 fe')
            break
(W/'spi.bin').write_bytes(d)
print('SPI status test image sha256',hashlib.sha256(d).hexdigest())
