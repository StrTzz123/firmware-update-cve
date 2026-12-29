"""Make a newc archive with the tar metadata, adding only the lab overlay."""
import os, stat, tarfile, itertools
from pathlib import Path
w = Path(os.environ['W'])
out = Path(os.environ['OUT'])
seq = itertools.count(1)
def put(name, mode, data=b'', uid=0, gid=0, ts=0, major=0, minor=0):
    path = name.encode() + b'\0'
    fields = (next(seq), mode, uid, gid, 1, int(ts), len(data), 0, 0, major, minor, len(path), 0)
    stream.write(b'070701' + b''.join(('%08x'%i).encode() for i in fields) + path)
    stream.write(b'\0' * (-stream.tell()%4))
    stream.write(data)
    stream.write(b'\0' * (-stream.tell()%4))
with (w/'initrd.cpio').open('wb') as stream, tarfile.open(w/'payload','r:') as tar:
    for e in tar:
        name = e.name.removeprefix('./')
        if name in ('.', ''): continue
        assert not name.startswith('/') and '..' not in Path(name).parts
        if e.isdir(): kind, data = stat.S_IFDIR, b''
        elif e.issym(): kind, data = stat.S_IFLNK, e.linkname.encode()
        elif e.isfile() or e.islnk(): kind, data = stat.S_IFREG, tar.extractfile(e).read()
        else: raise ValueError(e.name)
        if name == 'etc/inittab':
            data += b'\n::once:/bin/touch /tmp/rc-finished\n'
        put(name,kind|e.mode,data,e.uid,e.gid,e.mtime)
    put('dev/console',stat.S_IFCHR|0o600,major=5,minor=1)
    put('dev/null',stat.S_IFCHR|0o666,major=1,minor=3)
    put('lab',stat.S_IFDIR|0o755)
    for f in [out/'start',out/'observe',w/'module']:
        put('lab/'+f.name,stat.S_IFREG|0o755,f.read_bytes())
    for name in ['virtio_mmio','failover','net_failover','virtio_net','virtio-rng']:
        f = Path.home()/'datasets/kernels/arm_virt/modules'/(name+'.ko')
        put('lab/'+f.name,stat.S_IFREG|0o644,f.read_bytes())
    put('TRAILER!!!',0)
    stream.write(b'\0' * (-stream.tell()%512))
