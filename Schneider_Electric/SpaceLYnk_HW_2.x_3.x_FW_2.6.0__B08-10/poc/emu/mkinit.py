"""Make the B08-10 lab initramfs: the vendor rootfs tar with its metadata plus a small lab overlay.

usage: mkinit3.py <payload.tar> <out/initrd.cpio> <lab scripts dir> <kernel modules dir>
Vendor files are byte-identical to the tar. The only vendor file changed is /etc/inittab
(two lab lines appended). Lab additions: /init, /lab/*, /home/x/busybox (see README).
"""
import os, stat, tarfile, itertools, sys
from pathlib import Path
payload, outpath, scripts, kmods = (Path(a) for a in sys.argv[1:5])
seq = itertools.count(1)
def put(name, mode, data=b'', uid=0, gid=0, ts=0, major=0, minor=0):
    path = name.encode() + b'\0'
    fields = (next(seq), mode, uid, gid, 1, int(ts), len(data), 0, 0, major, minor, len(path), 0)
    stream.write(b'070701' + b''.join(('%08x' % i).encode() for i in fields) + path)
    stream.write(b'\0' * (-stream.tell() % 4))
    stream.write(data)
    stream.write(b'\0' * (-stream.tell() % 4))
MODULES = ['virtio_mmio', 'failover', 'net_failover', 'virtio_net', 'virtio-rng', 'virtio_blk']
count = 0
with outpath.open('wb') as stream, tarfile.open(payload, 'r:') as tar:
    for e in tar:
        name = e.name.removeprefix('./')
        if name in ('.', ''):
            continue
        assert not name.startswith('/') and '..' not in Path(name).parts
        if e.isdir(): kind, data = stat.S_IFDIR, b''
        elif e.issym(): kind, data = stat.S_IFLNK, e.linkname.encode()
        elif e.isfile() or e.islnk(): kind, data = stat.S_IFREG, tar.extractfile(e).read()
        else: raise ValueError(e.name)
        if name == 'etc/inittab':
            data += b'\n::once:/bin/touch /tmp/rc-finished\n::wait:/bin/ash /lab/lab.sh\n'
        if name == 'bin/busybox':
            busybox = data
        put(name, kind | e.mode, data, e.uid, e.gid, e.mtime)
        count += 1
    put('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
    put('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
    put('newroot', stat.S_IFDIR | 0o755)          # mount point of the emulated rootfs partition
    put('lab', stat.S_IFDIR | 0o755)
    put('init', stat.S_IFREG | 0o755, (scripts / 'init').read_bytes())
    for f in ['lab.sh', 'watch.sh']:
        put('lab/' + f, stat.S_IFREG | 0o755, (scripts / f).read_bytes())
    put('lab/module', stat.S_IFREG | 0o755, (scripts / 'module').read_bytes())
    for m in MODULES:
        put('lab/%s.ko' % m, stat.S_IFREG | 0o644, (kmods / (m + '.ko')).read_bytes())
    # lab-only: a spare busybox under /root (a directory the vendor erase step keeps)
    put('root/x', stat.S_IFDIR | 0o755)
    put('root/x/busybox', stat.S_IFREG | 0o755, busybox)
    put('TRAILER!!!', 0)
    stream.write(b'\0' * (-stream.tell() % 512))
print('initramfs entries from vendor tar:', count, 'size:', outpath.stat().st_size)
