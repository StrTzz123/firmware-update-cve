from pathlib import Path
import os, struct, zlib
root=Path('_work/rootfs')
data=Path('sample.fw').read_bytes()
magic,hcrc,stamp,size,load,entry,dcrc=struct.unpack('>7I',data[:28])
patch=data[:4]+bytes(4)+data[8:64]
assert magic==0x27051956 and zlib.crc32(patch)==hcrc
assert zlib.crc32(data[64:64+size])==dcrc
print(f'uImage CRC32 header={hcrc:08x}, kernel={dcrc:08x}, both OK')
expected=set()
nfiles=nlinks=ndirs=0
for row in Path('out/squashfs-list.txt').read_text().splitlines():
    if 'squashfs-root/' not in row: continue
    meta, rel=row.split('squashfs-root/',1)
    rel, _, target=rel.partition(' -> ')
    expected.add(rel)
    p=root/rel
    if rel=='dev/console':
        assert row.startswith('c') and not p.exists()
    elif row.startswith('l'):
        assert p.is_symlink() and os.readlink(p)==target, rel
        nlinks+=1
    elif row.startswith('-'):
        assert p.is_file() and p.lstat().st_size==int(meta.split()[2]), rel
        nfiles+=1
    elif row.startswith('d'):
        assert p.is_dir() and not p.is_symlink(), rel
        ndirs+=1
    else: raise ValueError(row)
actual={str(f.relative_to(root)) for f in root.rglob('*')}
assert expected-actual=={'dev/console'} and not actual-expected
print(f'SquashFS paths (excluding root)={len(expected)}, extracted={len(actual)}, missing only dev/console')
print(f'{nfiles} files match in size, {nlinks} symlinks match in target, {ndirs} directories present (excluding root)')
print('Device dev/console (5,1) supplied in initramfs.')
