"""Verify and unpack the RST1 records and the CoB1 directory in this specific sample."""
from pathlib import Path
from hashlib import sha256
from struct import unpack_from
import re
w=Path(__file__).resolve().parents[1]/'_work'
k=w/'streaming_client_kit_v322_20220308'
src=k/'update_rescue'
lst={0xc000:'stream.rom',0xc100:'fs.bin',0xc200:'sg.bin',0xc400:'bclio.bin',0xc500:'streamapp.cob',0xce00:'rupdate.rom'}
buf=(src/'compound.bin').read_bytes()
pos=0
img=bytearray(b'\xff'*0x400000)
print('RST1 records in compound.bin, offsets in hex. Flash address = (seg << 8) + off per linux_mac/main.c.')
seen=[]
while pos<len(buf):
    hdr=buf[pos:pos+36]
    m=re.fullmatch(rb'RST1 Seg:([0-9A-F]{4}) Off:([0-9A-F]{4}) Len:([0-9A-F]{8})\x00',hdr)
    assert m
    seg,off,n=[int(x,16) for x in m.groups()]
    print('%06x'%pos,hdr[:-1].decode(),end=' ')
    pos+=36
    payload=buf[pos:pos+n];pos+=n
    if n==0:
        assert seg in (0xffff,0);print('marker');continue
    name=lst[seg]
    index=(seg-0xc000)//256
    raw=(src/name).read_bytes()
    assert off==0 and payload==raw+b'\0'*(len(raw)&1)
    twin='WEB%02d'%index
    assert (k/'gold_unit'/twin).read_bytes()==raw
    print(name,twin,'match','unpadded='+str(len(raw)),'SHA256='+sha256(raw).hexdigest())
    start=(seg<<8)+off-0xc00000
    img[start:start+n]=payload
    seen.append(seg)
assert pos==len(buf) and seen==list(lst)
boot=(src/'UNIFULL.SPB').read_bytes()
img[0x3f0000:0x3f0000+len(boot)]=boot
assert len(img)==4194304
(w/'flash.bin').write_bytes(img)
print('Diagnostic flash.bin backed by RST1 + UNIFULL.SPB at FF0000, FF-filled gaps. SHA256',sha256(img).hexdigest())
print('config.bin == EEPRO', (src/'config.bin').read_bytes()==(k/'gold_unit/EEPRO').read_bytes())
print('exfull.spb == FBOOT', (src/'exfull.spb').read_bytes()==(k/'gold_unit/FBOOT').read_bytes())
print('CoB1 directory in WEB05. offset, size, name, match with webuidevkit/streamapp')
d=(src/'streamapp.cob').read_bytes()
assert d[:4]==b'CoB1'
i=4;count=0;end=None
while d[i]:
    nb,length,ptr=unpack_from('<BHI',d,i)
    name=d[i+7:i+7+nb].decode('ascii')
    assert Path(name).name==name
    assert end is None or ptr==end
    if not count:first=ptr
    end=ptr+length
    assert d[ptr:end]==(k/'webuidevkit'/'streamapp'/name).read_bytes()
    print('%06x %6d %-26s match'%(ptr,length,name))
    i+=7+nb;count+=1
assert end==len(d) and i+1==first
print('Matched all',count,'CoB1 entries. No trailing data.')
