from pathlib import Path
import struct
s=Path('sample.fw').read_bytes()
pos=60
print('header_off  type        payload_off  payload_len  terminator  member')
for expected in ('uImage_kernel','Brickcom.cab','Activex.cfg','rootfs.img'):
    tag,n,_,raw=struct.unpack_from('<III32s',s,pos)
    assert n>=44 and raw.rstrip(b'\x00').decode()==expected and s[pos+n]==0xff
    print(f'{pos:10d}  0x{tag:08x}  {pos+44:11d}  {n-44:11d}  {pos+n:10d}  {expected}')
    Path('_work',expected).write_bytes(s[pos+44:pos+n])
    pos+=n+1
assert pos==len(s)
