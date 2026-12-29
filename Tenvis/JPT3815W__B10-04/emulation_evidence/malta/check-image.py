"""Compare files packed into the test initramfs with the freshly unpacked rootfs."""
import hashlib
from pathlib import Path
w=Path('_work/b4')
raw=(w/'guest.cpio').read_bytes()
elf={}
pos=0
while pos<len(raw):
    assert raw[pos:pos+6]==b'070701'
    vals=[int(raw[i:i+8],16) for i in range(pos+6,pos+110,8)]
    n=pos+110
    path=raw[n:n+vals[11]-1].decode()
    if path=='TRAILER!!!': break
    data=(n+vals[11]+3)&~3
    elf[path]=raw[data:data+vals[6]]
    pos=(data+vals[6]+3)&~3
else:raise AssertionError('no trailer')
count=0
for p in (w/'rootfs').rglob('*'):
    name=p.relative_to(w/'rootfs').as_posix()
    if p.is_symlink(): content=bytes(p.readlink())
    elif p.is_file():content=p.read_bytes()
    else:continue
    arcname='lab/switch' if name=='bin/switch' else name
    assert elf[arcname]==content, name
    count+=1
    if name in ['bin/goahead','bin/busybox','bin/nvram_daemon','sbin/internet.sh','etc_ro/inittab','etc_ro/rcS','bin/switch']:
        print('OK',hashlib.sha256(content).hexdigest(),name,'->',arcname)
print('Unchanged file or symlink payloads:',count)
print('Added or substituted in RAM:')
for k in sorted(elf):
    if k.startswith('lab/') or k=='bin/switch':
        print(k,len(elf[k]),hashlib.sha256(elf[k]).hexdigest())
print('cpio SHA256',hashlib.sha256(raw).hexdigest())
