"""Build a newc initramfs. Reconstruct guest ownership/modes/device nodes without host root."""
import gzip, os, re, stat, sys
from pathlib import Path
D=Path(__file__).resolve().parents[1]
W=D/'_work'
O=D/'out'
stage=sys.argv[1]
assert stage in ('loader','system')
offsets=[1703228] if stage=='loader' else [2037325,6989535,11384652,11921348]
entries={}
for offset in offsets:
    fs=W/f'fs-{offset}'
    for line in (W/f'{offset}.ls').read_text().splitlines():
        head,sep,name=line.partition(' squashfs-root')
        if not sep or not name: continue
        name=name.split(' -> ')[0].lstrip('/')
        assert '..' not in name.split('/')
        f=fs/name
        mode,owner,*rest=head.split()
        uid,gid=map(int,owner.split('/'))
        bits={'-':stat.S_IFREG,'c':stat.S_IFCHR,'d':stat.S_IFDIR,'l':stat.S_IFLNK}[mode[0]]
        for i,c in enumerate(mode[1:]):
            if c in 'rwxts': bits |= 1<<(8-i)
        if mode[3] in 'sS': bits |= stat.S_ISUID
        if mode[6] in 'sS': bits |= stat.S_ISGID
        if mode[9] in 'tT': bits |= stat.S_ISVTX
        if stat.S_ISCHR(bits):
            assert name=='dev/console' and rest[:2]==['5,','1']
            data=b''
        elif stat.S_ISLNK(bits):
            data=os.fsencode(os.readlink(f))
        elif stat.S_ISDIR(bits): data=b''
        else:
            data=f.read_bytes()
            assert len(data)==int(rest[0])
        entries[name]=(bits,uid,gid,data)
def add(name,data,mode=0o100755):
    entries[name]=(mode,0,0,data)
if stage=='system':
    for mod in ['mii','pcnet32']:
        add(mod+'.ko',(Path.home()/'datasets/kernels/malta_419_modules'/(mod+'.ko')).read_bytes(),0o100644)
    add('init',(O/'init.sh').read_bytes())
    add('observe',(O/'observe.sh').read_bytes())
    # Keep sysinit/rcS as supplied, then run observations on the console before getty.
    mode,u,g,table=entries['etc/inittab']
    marker=b'::sysinit:/etc/init.d/rcS'
    assert table.count(marker)==1
    entries['etc/inittab']=(mode,u,g,table.replace(marker,marker+b'\n::sysinit:/observe'))
add('TRAILER!!!',b'',0)
with gzip.GzipFile(filename=str(W/(stage+'.cpio.gz')),mode='wb',compresslevel=3,mtime=0) as out:
    for n,(name,(bits,u,g,data)) in enumerate(entries.items(),1):
        path=os.fsencode(name)+b'\x00'
        maj,minr=(5,1) if name=='dev/console' else (0,0)
        fields=(n,bits,u,g,2 if stat.S_ISDIR(bits) else 1,0,len(data),0,0,maj,minr,len(path),0)
        h=b'070701'+b''.join(b'%08x'%i for i in fields)+path
        out.write(h+b'\0'*(-len(h)%4)+data+b'\0'*(-len(data)%4))
    out.write(b'\0'*(-out.tell()%512))
print(stage,len(entries)-1,'entries')
