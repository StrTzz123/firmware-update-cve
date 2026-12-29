"""Repack the complete rdump, restoring ext4 ownership and modes from 7z metadata."""
import os, pathlib, stat, time, itertools, collections
P = pathlib.Path
W, O = P(os.environ['W']), P(os.environ['O'])
R = W/'rootfs'
K = P.home()/'datasets/kernels/arm_virt'
metadata = {}
for record in (W/'metadata').read_text().split('----------\n',1)[1].split('\n\n'):
    d = dict(line.split(' = ',1) for line in record.splitlines() if ' = ' in line)
    if 'Path' in d:
        metadata[d['Path']] = d
# 7z exposes the internal ext4 journal as a pseudo-file, absent from the mounted tree.
metadata.pop('[SYS]/Journal', None)
walk = [p for p in R.rglob('*')]
assert set(metadata) == {p.relative_to(R).as_posix() for p in walk}
out = (W/'venus.cpio').open('wb')
ids = itertools.count(500000)
reg = stat.S_IFREG
def entry(name, mode, data=b'', uid=0, gid=0, mtime=0, ino=None, links=1, major=0, minor=0):
    label = os.fsencode(name)+b'\0'
    vals = (ino or next(ids),mode,uid,gid,links,mtime,len(data),0,1,major,minor,len(label),0)
    hdr = b'070701'+''.join('%08x'%x for x in vals).encode()+label
    out.write(hdr + bytes(-len(hdr)%4))
    out.write(data)
    out.write(bytes(-len(data)%4))
seen = set()
for path in sorted(walk):
    n = path.relative_to(R).as_posix()
    d = metadata[n]
    st = path.lstat()
    mode = st.st_mode
    for m in range(0,0o10000,0o1000):
        v = (mode & ~0o7000) | m
        if stat.filemode(v)==d['Mode']:
            mode = v
            break
    else:
        raise ValueError((n,oct(mode),d['Mode']))
    ino = int(d['iNode'])
    links = int(d['Links'])
    if stat.S_ISDIR(mode):
        b = b''
    elif stat.S_ISLNK(mode):
        b = os.fsencode(os.readlink(path))
        assert len(b) == int(d['Size']), n
    elif stat.S_ISREG(mode):
        b = path.read_bytes()
        assert len(b) == int(d['Size']), n
        if n=='etc/fstab':
            b = b'\n'.join(l for l in b.split(b'\n') if b'/dev/mmcblk1p5' not in l)
        if n=='etc/inittab':
            b = b'\n'.join(l for l in b.split(b'\n') if not l.startswith(b'S0:'))
        if ino in seen:
            b = b''
        seen.add(ino)
    else:
        raise ValueError(n)
    entry(n,mode,b,int(d['User']),int(d['Group']),int(st.st_mtime),ino,links)
print('Repacked',len(metadata),'rootfs entries')
entry('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
entry('lab',stat.S_IFDIR|0o755)
for mod in 'virtio_mmio failover net_failover virtio_net virtio_console virtio-rng'.split():
    entry('lab/'+mod+'.ko',reg|0o644,(K/'modules'/(mod+'.ko')).read_bytes())
for script in ['start','observe']:
    entry('lab/'+script,reg|0o755,(O/(script+'.sh')).read_bytes())
entry('TRAILER!!!',0)
out.write(bytes(-out.tell()%512))
print('Archive size',out.tell())
out.close()
