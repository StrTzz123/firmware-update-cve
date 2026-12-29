"""Read the two contiguous 20-byte resource tables from this exact sample."""
from pathlib import Path
from collections import Counter
import struct, re, hashlib
r=Path('_work/rootfs')
b=(r/'part1.bin').read_bytes()
files=r/'resources'
files.mkdir(exist_ok=True)
raw=Path('sample.fw').read_bytes()
(r/'main-header.bin').write_bytes(raw[:256])
(r/'loader-header.bin').write_bytes(raw[0x81eebc:0x81efbc])
print('--- Header fields <5I: load, unpacked size incl header, flags, package bytes, entry ---')
for name in ['main','loader']:
 h=(r/(name+'-header.bin')).read_bytes()
 print(name,*(hex(x) for x in struct.unpack_from('<5I',h)))
print('--- Board register table, file offsets 0xbccf88..0xbccff4, base 0xf1000000 ---')
for p in range(0xbccf88,0xbccff4,12):
 a,rel,sz=struct.unpack_from('<3I',b,p)
 print(b[a-0x30100:a-0x30100+50].split(b'\0')[0].decode(), hex(0xf1000000+rel),hex(sz))
types=Counter()
for num,(first,limit,blob) in enumerate([(0xbd588c,0xbd6818,(r/'part2.bin').read_bytes()),(0xbd6818,0xbd77a4,raw[0x7ba090:0x81eebc])]):
 pos=0
 print('--- %s ---'%(('part2.bin','sample.fw+0x7ba090')[num]))
 print('table_offset blob_offset bytes sha256 extracted_path')
 for p in range(first,limit,20):
  addr,size,flag,off,k=struct.unpack_from('<5I',b,p)
  offname=addr-0x30100
  name=b[offname:offname+140].split(b'\0')[0].decode()
  assert re.fullmatch('[a-zA-Z0-9_@. +()-]+',name) and not name.startswith('.'),repr(name)
  assert off==pos and k==1-num and off+size<=len(blob)
  chunk=blob[off:off+size]
  pos=off+size
  if num:
   pos=(pos+3)&~3
   assert chunk.startswith((b'\x89PNG',b'GIF8',b'\xff\xd8',b'BM',b'\x00\x00\x01')),name
  target=files/(f'{(p-0xbd588c)//20:03d}_'+name)
  target.write_bytes(chunk)
  types[target.suffix]+=1
  print('0x%08x 0x%08x %d %s %s'%(p,off,size,hashlib.sha256(chunk).hexdigest(),target))
 assert pos==len(blob)
 print('records =',(limit-first)//20,'bytes incl. alignment =',pos)
print('Resource file types',dict(types),'total',sum(types.values()))
