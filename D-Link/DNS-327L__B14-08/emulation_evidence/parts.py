import pathlib as p,struct,zlib
w=p.Path('_work')
d=next((w/'zip').glob('*')).read_bytes()
for n,i in enumerate([0,8,16,24]):
 off,sz=struct.unpack_from('<II',d,i)
 seg=d[off:off+sz]
 print('part',n,off,sz,len(seg),seg[:10].hex())
 assert len(seg)==sz
 if n<2:
  head=bytearray(seg[:64]); magic,hcrc,time,size,load,entry,crc=struct.unpack_from('>7I',head)
  head[4:8]=bytes(4)
  assert magic==0x27051956 and zlib.crc32(head)==hcrc
  seg=seg[64:64+size]; assert zlib.crc32(seg)==crc
  print('uImage header/data CRC OK, data length',len(seg))
 if n in (1,3): seg=zlib.decompress(seg,31)
 (w/['zImage','ramdisk','usr.sqfs','extra'][n]).write_bytes(seg)
