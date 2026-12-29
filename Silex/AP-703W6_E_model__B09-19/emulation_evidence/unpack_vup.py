"""Read the 3 extents in the supplied AP-703W6 E .VUP container."""
from pathlib import Path
import struct, sys
src=Path(sys.argv[1])
data=src.read_bytes()
assert data[:4]==b'.VUP' and int.from_bytes(data[0x3b:0x3f],'big')+0x45==len(data)
# The packet payload uses a fixed fill pattern, indexed by record position.
fills=bytes.fromhex('c3 f3 bc 8a cc e5 d7 9f')
tables=[bytes(v ^ fill for v in range(256)) for fill in fills]
p,number,expected=0x4f,1,None
vols={}
while p<len(data):
    op,seq,address,size=struct.unpack_from('>HHIH',data,p)
    assert op==3
    if seq==0xffff:
        assert address==size==0 and p+14==len(data)
        break
    assert seq==number and 0<size<=480
    payload=data[p+10:p+10+size]
    assert sum(payload)%65536==struct.unpack_from('>H',data,p+10+size)[0],seq
    if address!=expected:
        vol=bytearray()
        vols[address]=vol
        print(f'record={seq} file_offset=0x{p:x} address=0x{address:x}')
    vol.extend(payload.translate(tables[(seq-1)%8]))
    p+=12+size
    expected=address+size
    number+=1
assert number==63906 and seq==65535
print('validated',number-1,'records (sequence, size and sum16)')
for start,vol in vols.items():
    out=Path('_work') / f'part-{start:08x}.bin'
    out.write_bytes(vol)
    print(out, len(vol),vol[:16].hex())
