"""Make newc from original unsquashfs -lln modes, owners, symlinks and device numbers.
No mknod or chroot on the host. Arguments: workspace version kernel_dir.
"""
import gzip, os, pathlib, re, stat, struct, sys
from pathlib import Path
work, v, kdir = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
root = work / ('root'+v)
entries = set()
buf = bytearray()
def pad():
    buf.extend(b'\0'*(-len(buf)%4))
def add(name, mode, data=b'', major=0, minor=0, uid=0, gid=0):
    assert name not in entries and '..' not in Path(name).parts and not name.startswith('/')
    entries.add(name)
    s = os.fsencode(name)+b'\0'
    fields = [len(entries), mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, 0,
              len(data), 0, 0, major, minor, len(s), 0]
    buf.extend(b'070701'+b''.join(b'%08x'%i for i in fields)+s)
    pad()
    buf.extend(data)
    pad()
types={'-':stat.S_IFREG, 'd':stat.S_IFDIR, 'l':stat.S_IFLNK,
       'c':stat.S_IFCHR, 'b':stat.S_IFBLK}
for line in (work/(v+'.list')).read_text().splitlines():
    fields, sep, tail = line.partition(' squashfs-root')
    assert sep, line
    if not tail: continue
    path = tail[1:].split(' -> ')[0]
    perm, owner, *details = fields.split()
    uid, gid = map(int,owner.split('/'))
    t = perm[0]
    mode = types[t] | int(''.join('0' if x=='-' else '1' for x in perm[1:]), 2)
    assert stat.filemode(mode)==perm
    major=minor=0
    data=b''
    if t in 'cb':
        major,minor=map(int,''.join(details[:-2]).split(','))
    elif t=='l':
        data=os.fsencode(os.readlink(root/path))
    elif t=='-':
        data=(root/path).read_bytes()
        assert len(data)==int(details[0]),path
    add(path,mode,data,major,minor,uid,gid)
print('original entries (excluding /)',len(entries))
add('lab',0o40755)
for mod in ['mii.ko','pcnet32.ko']:
    add('lab/'+mod,0o100644,(kdir/'modules'/mod).read_bytes())
add('lab/start',0o100755,(work/'start').read_bytes())
add('TRAILER!!!',0)
buf.extend(b'\0'*(-len(buf)%512))
(work/(v+'.cpio.gz')).write_bytes(gzip.compress(buf,compresslevel=2,mtime=0))
# For the vendor-kernel diagnostic only, put the unmodified decompressed
# payload in one ELF32 BE PT_LOAD at the load and entry addresses from the image.
raw=(work/(v+'.kernel')).read_bytes()
img=next((work/'zip').glob('TRENDNET-2-*.hex' if v=='2' else 'TEG-*.hex')).read_bytes()
off=(128 if v=='2' else 345552)-64
load,entry=struct.unpack_from('>II',img,off+16)
assert load<=entry<load+len(raw)
h=struct.pack('>16sHHIIIIIHHHHHH',b'\x7fELF\x01\x02\x01',2,8,1,entry,52,0,0x50001000,52,32,1,0,0,0)
p=struct.pack('>8I',1,4096,load,load,len(raw),len(raw),7,4096)
(work/(v+'.elf')).write_bytes((h+p).ljust(4096,b'\0')+raw)
print('kernel PT_LOAD',hex(load),'entry',hex(entry))
