import re, struct, zlib, hashlib, sys
from pathlib import Path
b=Path(sys.argv[1]).read_bytes()
out=Path("extracted"); out.mkdir(exist_ok=True)
u=lambda off: struct.unpack_from("<I",b,off)[0]
print("size",len(b),"sha256",hashlib.sha256(b).hexdigest())
print("hdr",[hex(u(i)) for i in range(0,20,4)])
S,E=u(12),u(16); base=S-4
print("crc word0 %#x  crc32(file[4:4+E-S]) %#x  len %#x  tail %d"%(u(0),zlib.crc32(b[4:4+E-S])&0xffffffff,E-S,len(b)-(4+E-S)))
print("tail nonzero bytes:",sum(1 for x in b[4+E-S:] if x))
(out/"application.bin").write_bytes(b)
table=b.rindex(b[4:12])-4
vec=b[table:table+0x1ac]
Path("reset.bin").write_bytes(struct.pack("<I",u(0xb2b8))+vec[4:])
Path("bank1.bin").write_bytes(b[:0xf0000]); Path("bank2.bin").write_bytes(b[0xf0000:])
print("table %#x vec[0] %#x"%(table,u(0xb2b8)))
for i,match in enumerate(re.finditer(rb"HTTP/1\.1 200 OK\r\nCache-Control:",b),1):
    a=match.start(); h=b.index(b"\r\n\r\n",a)+4
    n=int(re.search(rb"Content-Length: (\d+)",b[a:h])[1]); body=b[h:h+n]
    ext="html" if b"text/html" in b[a:h] else "ico"
    name="obj%02d_%06x"%(i,a)
    (out/(name+".headers")).write_bytes(b[a:h]); (out/(name+"."+ext)).write_bytes(body)
    print(name,"hdr@%#x body@%#x len %d"%(a,h,n))
