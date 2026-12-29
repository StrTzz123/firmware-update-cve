import struct, collections, pathlib
b=pathlib.Path('sample.fw').read_bytes()
start=0x380000
dest=pathlib.Path('_work')
assert b[start:start+2]==b'\x85\x19'
s=start
count=collections.Counter()
parents=set()
dirs={1}
while s<len(b)-12:
    magic,t,l=struct.unpack_from('<HHI',b,s)
    if magic==0x1985 and 12<=l<=len(b)-s:
        if t==0xe001:
            parent,ver,ino=struct.unpack_from('<III',b,s+12)
            name=b[s+40:s+40+b[s+28]]
            assert name and name not in (b'.', b'..') and b'/' not in name and b'\0' not in name
            if b[s+29]==4: dirs.add(ino)
            parents.add(parent)
        count[hex(t)]+=1
        s+=(l+3)&~3
    else:
        s=b.find(b'\x85\x19',s+4)
        if s<0:break
assert parents<=dirs
print(count)
(dest/'root.jffs2').write_bytes(b[start:])
n=struct.unpack_from('>I',b,0x8000c)[0]
(dest/'firmware.zImage').write_bytes(b[0x80040:0x80040+n])
