"""Build a newc initramfs without privileged mknod or following symlinks."""
import gzip, stat, os, itertools
from pathlib import Path
out = Path(__file__).resolve().parent
work = out.parent / '_work'
root = work / 'rootfs'
mods = Path.home() / 'datasets/kernels/malta_419_modules'
buf = bytearray()
def pad():
    buf.extend(bytes(-len(buf)%4))
inos = itertools.count(1)
def add(name, mode=0, data=b'', rdev=(0,0), mtime=0):
    nm = os.fsencode(name)+b'\0'
    vals = [next(inos),mode,0,0,2 if stat.S_ISDIR(mode) else 1,mtime,len(data),0,0,*rdev,len(nm),0]
    buf.extend(b'070701' + ''.join(f'{x:08x}' for x in vals).encode() + nm)
    pad()
    buf.extend(data)
    pad()
for p in sorted(root.rglob('*')):
    name=p.relative_to(root).as_posix()
    st=p.lstat()
    if stat.S_ISREG(st.st_mode):
        data=p.read_bytes()
    elif stat.S_ISLNK(st.st_mode):
        data=os.fsencode(os.readlink(p))
    else:
        assert stat.S_ISDIR(st.st_mode)
        data=b''
    add(name,st.st_mode,data,mtime=int(st.st_mtime))
for name,mode,dev in [('console',0o600,(5,1)),('null',0o666,(1,3)),('ttyS0',0o600,(4,64)),('ttyS1',0o600,(4,65))]:
    if not (root/'dev'/name).exists(): add('dev/'+name,stat.S_IFCHR|mode,rdev=dev)
add('lab',stat.S_IFDIR|0o755)
for ko in ['mii.ko','pcnet32.ko']:
    add('lab/'+ko,stat.S_IFREG|0o644,(mods/ko).read_bytes())
import sys
case = sys.argv[1] if len(sys.argv)>1 else 'firmware'
if case!='firmware':
    for name in ['busd','labnv.so']:
        add('lab/'+name,stat.S_IFREG|0o755,(work/name).read_bytes())
    add('init',stat.S_IFREG|0o755,(out/'init-nv.sh').read_bytes())
    add('lab/observe.sh',stat.S_IFREG|0o755,(out/('observe-auto.sh' if case=='auto' else 'observe-nv.sh')).read_bytes())
else:
    add('init',stat.S_IFREG|0o755,(out/'init.sh').read_bytes())
    add('lab/observe.sh',stat.S_IFREG|0o755,(out/'observe.sh').read_bytes())
add('TRAILER!!!')
buf.extend(bytes(-len(buf)%512))
(work/'root.cpio.gz').write_bytes(gzip.compress(buf,compresslevel=5,mtime=0))
print('newc bytes',len(buf),'gzip bytes',(work/'root.cpio.gz').stat().st_size)
