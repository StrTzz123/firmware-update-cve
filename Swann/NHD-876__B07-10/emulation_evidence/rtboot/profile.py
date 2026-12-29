"""One optional in-memory JFFS2 directory entry using an existing sensor profile."""
from pathlib import Path
import struct,os,zlib
r=Path(os.environ['RUN'])
x=bytearray(Path('sample.fw').read_bytes())
def crc(b):
    return struct.pack('<I',zlib.crc32(b,0xffffffff)^0xffffffff)
o=0x2c0000+0x85588
assert x[o+40:o+40+x[o+28]]==b'ipc_def_db_sc5238_mipi.txt'
assert x[o+8:o+12]==crc(x[o:o+8]) and x[o+32:o+36]==crc(x[o:o+32])
name=b'ipc_def_db.txt'
d=bytearray(x[o:o+32])
struct.pack_into('<I',d,4,40+len(name))
d[8:12]=crc(d[:8])
struct.pack_into('<I',d,16,400)
d[28]=len(name)
d+=crc(d)+crc(name)+name
p=0x2c0000+0x250000
if x[p:p+2]==b'\x85\x19':p+=12
assert x[p:p+len(d)]==b'\xff'*len(d)
x[p:p+len(d)]=d
print('Temporary dirent in private flash copy only,',hex(p),'length',len(d),'rsc/ipc_def_db.txt -> inode 30 (ipc_def_db_sc5238_mipi.txt)')
(r/'flash-copy.bin').write_bytes(x)

