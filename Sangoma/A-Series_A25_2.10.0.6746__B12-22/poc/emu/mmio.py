"""Optional test-only MMIO relocation on a disposable image copy."""
import os, struct, hashlib
from pathlib import Path
W=Path(os.environ['W'])
img=bytearray((W/'image.bin').read_bytes())
assert hashlib.sha256(img).hexdigest()=='aff91c3b7a504540cec3160b0d0e26b3cc4c53a92862585e493ce8e49c542d40'
print('Only relocate LUI for direct reads/writes to 0xbafe0c00..0xbafe0cff into 0xa1fe0c00..0xa1fe0cff (test RAM).')
for i in range(0,len(img)-4,4):
    word,op=struct.unpack_from('>II',img,i)
    if word & 0xffe0ffff!=0x3c00bafe or (word>>16)&31!=(op>>21)&31: continue
    if op>>26 not in [32,33,35,36,37,40,41,43] or not 0xc00<=op&0xffff<=0xcff: continue
    print(f'{i+0x80004000:#010x} {word:08x} -> {(word&0xffff0000)|0xa1fe:08x}  following {op:08x}')
    img[i+2:i+4]=b'\xa1\xfe'
(W/'mmio.bin').write_bytes(img)
print('test image sha256',hashlib.sha256(img).hexdigest())
