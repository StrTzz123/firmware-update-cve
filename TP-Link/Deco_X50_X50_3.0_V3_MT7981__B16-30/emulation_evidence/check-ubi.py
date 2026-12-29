"""Check UBI PEB headers, ordinary static-volume data CRCs and LEB ordering."""
from pathlib import Path
import os,zlib
w=Path(os.environ["W"])
d=(w/'ubi.aligned').read_bytes()
wrapped=(w/'ubi.img').read_bytes()
assert len(d)==209*131072 and wrapped.startswith(d)
print("After last full PEB:",len(wrapped)-len(d),"bytes",repr(wrapped[len(d):][:12]))
vols={i:[] for i in range(3)}
def u32(x): return int.from_bytes(x,'big')
def crc(x): return zlib.crc32(x)^0xffffffff
empty=[]
for i in range(209):
    p=d[i*131072:][:131072]
    assert p[:4]==b'UBI#' and crc(p[:60])==u32(p[60:64]), i
    vid=p[2048:2112]
    if vid==b'\xff'*64:
        empty.append(i)
        continue
    assert vid[:4]==b'UBI!' and crc(vid[:60])==u32(vid[60:]), i
    if i<2:continue
    vol=u32(vid[8:12])
    assert vid[5]==2 and len(vols[vol])==u32(vid[12:16]), i
    size=u32(vid[20:24])
    body=p[4096:4096+size]
    assert len(body)==size and crc(body)==u32(vid[32:36]),i
    vols[vol].append(body)
print("EC CRC OK: 209; VID CRC OK: 204; all-FF VID indices:",empty)
for i,vol in enumerate(('uboot','kernel','rootfs')):
    img=next((w/'images/ubi.aligned').glob('*vol-'+vol+'.ubifs')).read_bytes()
    payload=b''.join(vols[i])
    assert img.startswith(payload)
    print(vol,len(vols[i]),"LEBs; all data CRCs OK; payload",len(payload),"bytes; image file",len(img),"bytes; payload matches")
    if i==1:assert (w/'rootfs/vmlinuz').read_bytes()==payload
print("Kernel FIT equals rootfs/vmlinuz. All checks passed.")
