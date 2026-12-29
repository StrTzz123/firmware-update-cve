from pathlib import Path
import struct,hashlib
fw=Path("sample.fw").read_bytes()
assert hashlib.sha256(fw).hexdigest()=="1b9d82918a84b245f2b9a9d4f403d55f753019df8d0dc01f43dbe73f45dc9abc"
print("DHI header:",fw[:84].replace(b'\0',b' ').decode())
pos=956
for slot,name in [(0x74,"bzImage"),(0x19c,"svr_image.gz"),(0x2b0,"extended_script.sh")]:
    offset,size=struct.unpack_from("<II",fw,slot)
    target=fw[slot+8:].split(b'\0',1)[0].decode()
    assert target.endswith("/"+name) and offset==pos and offset+size<=len(fw)
    blob=fw[offset:offset+size]
    print(f"{offset:#010x} {size:10d} {target} sha256={hashlib.sha256(blob).hexdigest()}")
    Path("_work",name).write_bytes(blob)
    pos+=size
assert pos==len(fw)
import gzip,shutil,zlib
raw=Path('_work/svr_image.gz').read_bytes()
gz=raw.translate(bytes(range(255,-1,-1)))
print("ones' complement gzip header",repr(gz[:27]))
Path('_work/rootfs.gz').write_bytes(gz)
with gzip.open('_work/rootfs.gz') as f,open('_work/rootfs.img','wb') as o:
    shutil.copyfileobj(f,o)
k=Path('_work/bzImage').read_bytes()
start=(k[0x1f1]+1)*512+struct.unpack_from('<I',k,0x248)[0]
Path('_work/vmlinux').write_bytes(zlib.decompress(k[start:],31))
