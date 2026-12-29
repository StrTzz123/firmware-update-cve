"""Stage an approximate 8 MiB NOR from the actual update payload, in guest RAM only."""
import os,struct,hashlib
from pathlib import Path
W=Path(os.environ['W'])
fw=Path('sample.fw').read_bytes()
img=bytearray((W/'spi.bin').read_bytes())
assert hashlib.sha256(img).hexdigest()=='6424ae44cc724a884a640732a1954db757ba348b67278492bd8e93b960d35d9e'
table={}
for n in range(9):
    t,base,size=struct.unpack_from('>III',img,0x7ae200+n*12)
    print('table',t,hex(base),hex(size))
    table[t]=(base-0xbf000000,size)
flash=bytearray(b'\xff'*0x800000)
def load(t,b,desc):
    off,sz=table[t]
    assert 0<=off and len(b)<=sz and off+sz<=len(flash)
    flash[off:off+len(b)]=b
    print('staged',desc,'at',hex(off),'bytes',len(b))
# Read path expects an image.z header at base + 34, then the backup size and backup.mmiset.
load(2,fw[32:66]+fw[0x1784db:],'34 leading bytes + image.z + backup')
load(4,fw[0x46:0xdb186],'HTML segment (hypothesis)')
load(6,fw[0xdb18b:0x1784db],'FONT segment (hypothesis)')
assert img[0xf918:0xf920]==bytes.fromhex('27bdffe8 afbf0014')
img[0xf918:0xf920]=struct.pack('>II',0x08000000|(0x01900000>>2),0)
print('Guest flash read at 0x80013918 mapped to read-only RAM device at 0x81900000')
for name,b in [('nor.bin',flash),('flash-test.bin',img)]:
    (W/name).write_bytes(b)
    print(name,hashlib.sha256(b).hexdigest())
