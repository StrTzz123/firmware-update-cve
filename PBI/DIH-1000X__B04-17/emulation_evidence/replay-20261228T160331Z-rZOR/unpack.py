from pathlib import Path
import tarfile, shutil, re, sys
src=Path('sample.fw')
work=Path('_work')
raw=work/'payload'
raw.mkdir()
with src.open('rb') as f:
    def n(k=4):
        v=f.read(k)
        assert len(v)==k
        return int.from_bytes(v,'little')
    version=f.read(n()).decode()
    count=n()
    print('version',version,'entries',count,flush=True)
    assert count < 1000
    for i in range(count):
        typ,flag=n(),n(1)
        name=f.read(n()).decode()
        size=n(8)
        assert re.fullmatch(r'[A-Za-z0-9_.-]+',name) and name not in ('.','..') and size<=src.stat().st_size-f.tell()
        print(f'{f.tell():10d} {size:10d} {typ} {flag} {name}',flush=True)
        with (raw/name).open('xb') as out:
            out.write(f.read(size))
    assert f.tell()==src.stat().st_size
print('exact EOF',src.stat().st_size,flush=True)
for archive in sorted(raw.glob('*.tar.xz')):
    dest=work/'trees'/archive.name[:-7]
    dest.mkdir(parents=True)
    with tarfile.open(archive,mode='r|xz') as t:
        for member in t:
            t.extract(member,dest,filter='data')
    print(archive.name, sorted(x.name for x in dest.iterdir())[:18],flush=True)
