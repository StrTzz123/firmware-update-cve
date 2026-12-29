#!/usr/bin/env python3
"""Build the PoC ramdisk (newc cpio) for the B15-02 full-system run (stdlib only).
Base recipe: emulation_evidence/mkinitramfs.py (Codex boot record of 2026-12-28):
the genuine package tar + the web UI package as /usr/www + 4 virtio kernel modules.
Added here: /lab/poc.sh, the /lab/bin stand-ins, the PoC images and the tampered package.
usage: mkinitramfs.py <_work>"""
from pathlib import Path, PurePosixPath
import tarfile, stat, itertools, os, sys
W = Path(sys.argv[1]).resolve()
L = Path(__file__).resolve().parent
out = (W / 'tos.cpio').open('wb')
counter = itertools.count(1)
def entry(path, mode, data=b'', uid=0, gid=0, mtime=0, rdev=(0, 0)):
    name = os.fsencode(path) + b'\x00'
    fields = [next(counter), mode, uid, gid, 1, int(mtime), len(data), 0, 0, *rdev, len(name), 0]
    out.write(b'070701' + b''.join(('%08x' % n).encode() for n in fields) + name)
    out.write(b'\x00' * (-out.tell() % 4))
    out.write(data)
    out.write(b'\x00' * (-out.tell() % 4))
def addtar(filename, prefix=''):
    with tarfile.open(filename, mode='r|*') as t:
        for info in t:
            name = PurePosixPath(info.name)
            assert not name.is_absolute() and '..' not in name.parts
            if not name.parts:
                continue
            path = prefix + str(name)
            if info.isdir():
                typ, data = stat.S_IFDIR, b''
            elif info.issym():
                typ, data = stat.S_IFLNK, os.fsencode(info.linkname)
            elif info.isfile():
                typ, data = stat.S_IFREG, t.extractfile(info).read()
            else:
                raise RuntimeError(info.name)
            entry(path, typ | info.mode, data, info.uid, info.gid, info.mtime)
    print('included', filename, 'as /' + prefix)
def addfile(src, dst):
    data = Path(src).read_bytes()
    entry(dst, stat.S_IFREG | (os.stat(src).st_mode & 0o777), data)
    return len(data)
addtar(W / 'sample.tar')
addtar(W / 'rootfs/usr/@appweb/www.bz2', 'usr/www/')
for d in ('dev', 'proc', 'sys', 'run', 'rom', 'overlay', 'lab', 'lab/bin', 'lab/mtdstub', 'lab/img'):
    entry(d, stat.S_IFDIR | 0o755)
entry('dev/console', stat.S_IFCHR | 0o600, rdev=(5, 1))
entry('dev/null', stat.S_IFCHR | 0o666, rdev=(1, 3))
for name in ['virtio_mmio', 'failover', 'net_failover', 'virtio_net']:
    p, = (W / 'l1' / 'k' / 'di' / 'lib' / 'modules').rglob(name + '.ko')
    entry('lab/' + p.name, stat.S_IFREG | 0o644, p.read_bytes())
    print('module', p.name)
for src, dst in (('poc.sh', 'lab/poc.sh'), ('lab_uname', 'lab/bin/uname'), ('lab_reboot', 'lab/bin/reboot'),
                 ('lab_mtd', 'lab/mtdstub/mtd'), ('lab_cat', 'lab/mtdstub/cat'), ('fake_mtd', 'lab/fake_mtd')):
    print('%-18s %8d bytes' % (dst, addfile(L / src, dst)))
print('%-28s %8d bytes' % ('lab/img/fw_genuine.img', addfile(W / 'rootfs/tmp/firmware_1g.img', 'lab/img/fw_genuine.img')))
for n in ('fw_tampered.img', 'fw_tampered_rehash.img'):
    print('%-28s %8d bytes' % ('lab/img/' + n, addfile(W / 'poc' / 'img' / n, 'lab/img/' + n)))
pkg = W / 'poc' / 'pkg'
for d in [pkg] + sorted(p for p in pkg.rglob('*') if p.is_dir()):
    rel = d.relative_to(pkg).as_posix()           # '.' for the package root itself
    entry('lab/pkg' if rel == '.' else 'lab/pkg/' + rel, stat.S_IFDIR | 0o755)
n = 0
for p in sorted(p for p in pkg.rglob('*') if p.is_file()):
    addfile(p, 'lab/pkg/' + p.relative_to(pkg).as_posix())
    n += 1
print('tampered package: %d files under /lab/pkg' % n)
entry('init', stat.S_IFREG | 0o755, (L / 'guest-init.sh').read_bytes())
entry('TRAILER!!!', 0)
out.write(b'\x00' * (-out.tell() % 512))
print('newc bytes', out.tell())
out.close()
