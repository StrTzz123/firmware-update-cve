"""Populate the guest-formatted scratch FAT12 volume with the intact upgrade member."""
import struct,hashlib
from pathlib import Path
w=Path('_work')
d=bytearray((w/'after.nor').read_bytes())
base=0x200000
bps,spc,res,copies,entries,sectors,media,spf=struct.unpack_from('<HBHBHHBH',d,base+11)
print('Offset, bytes/sector, sectors/cluster, reserved, FATs, root entries, sectors, media, sectors/FAT')
print(hex(base),bps,spc,res,copies,entries,sectors,media,spf)
assert (bps,spc,res,copies,entries,sectors,spf)==(2048,2,1,2,512,7168,3)
assert base+bps*sectors==len(d)
root=base+bps*(res+copies*spf)
data=root+entries*32
assert d[root:root+96]==bytes(96)
payload=next((w/'package').glob('NOS_*')).read_bytes()
length=len(payload)
sz=bps*spc
k=(length+sz-1)//sz
assert data+k*sz<=len(d)
short=b'SYSTEM~1Z  '
long='system_boot.Z'
check=0
for x in short:check=(((check&1)<<7)+(check>>1)+x)&255
assert len(long)==13
entry=bytearray(32)
entry[0]=0x41
entry[11]=0x0f
entry[13]=check
for i,pos in enumerate([1,3,5,7,9,14,16,18,20,22,24,28,30]):
    struct.pack_into('<H',entry,pos,ord(long[i]))
d[root:root+32]=entry
d[root+32:root+43]=short
d[root+43]=0x20
struct.pack_into('<HHHI',d,root+54,0,((2019-1980)<<9)|(2<<5)|27,2,length)
for j in range(copies):
    fat=base+bps*(res+j*spf)
    assert d[fat:fat+3]==bytes([media,255,255])
    for c in range(2,k+2):
        off=fat+3*c//2
        val=struct.unpack_from('<H',d,off)[0]
        nxt=0xfff if c==k+1 else c+1
        val=((val&0xf)|(nxt<<4)) if c%2 else ((val&0xf000)|nxt)
        struct.pack_into('<H',d,off,val)
d[data:data+length]=payload
(w/'before.nor').write_bytes(d)
print(f'{long} offset={data:#x} clusters={k} size={length} sha256={hashlib.sha256(payload).hexdigest()}')
for j in range(copies):
    out=bytearray()
    c=2
    while 2<=c<0xff8 and len(out)<k*sz:
        start=data+(c-2)*sz
        out.extend(d[start:start+sz])
        word=struct.unpack_from('<H',d,base+bps*(res+j*spf)+3*c//2)[0]
        c=(word>>(4*(c%2)))&4095
    assert c==0xfff and out[:length]==payload
    print('FAT copy',j+1,'readback OK')
print('scratch NOR SHA256',hashlib.sha256(d).hexdigest())
