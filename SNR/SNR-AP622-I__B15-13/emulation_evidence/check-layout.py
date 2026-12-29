import os, stat
from pathlib import Path
p=Path('_work/rootfs')
ls=Path('_work/sq.lst').read_text().splitlines()
expected={}
for s in ls:
    mode,uid,size,d,t,name=s.split(None,5)
    if mode[0] in "cb": name=s[s.index("squashfs-root"):] 
    name,_,link=name.partition(' -> ')
    assert name.startswith('squashfs-root')
    path=name[len('squashfs-root'):].lstrip('/') or '.'
    expected[path]=(mode[0],size,link)
actual={'.'} | {str(x.relative_to(p)) for x in p.rglob('*')}
print('SquashFS entries incl. root:',len(expected),'extracted:',len(actual))
print('Missing:',sorted(expected.keys()-actual),'extra:',sorted(actual-expected.keys()))
assert expected.keys()-actual=={'dev/console'} and not actual-expected.keys()
for f in actual:
    typ,size,link=expected[f]
    x=p/f
    st=x.lstat()
    assert stat.filemode(st.st_mode)[0]==typ,f
    if typ=='-': assert st.st_size==int(size),f
    if typ=='l': assert os.readlink(x)==link,f
print('Types, regular file sizes and symlink targets: OK')
