#!/usr/bin/env python3
"""B09-01 lab: assemble the initramfs (newc cpio) for the full-system QEMU run.

The vendor ext2 ramdisk cannot be used directly on the QEMU "virt" machine (the vendor
kernel/DTB are for TI AM335x and there is no U-Boot/NAND model), so the vendor rootfs is
packed as an initramfs together with a small lab init that mounts the virtual filesystems,
loads the virtio modules for the substitute kernel and then execs the vendor /sbin/init.
Owners/modes come from the original ext2 listing (7z l -slt).

Usage: python3 -I build_initramfs.py <workdir> <guest_script_dir> <payload_dir> <kernel_modules_dir>
  <workdir>/rootfs    vendor rootfs (debugfs rdump of the ramdisk component, read-only use)
  <workdir>/metadata  output of `7z l -slt ramdisk`
  guest_script_dir/guest-init.sh -> /lab/init ; guest_script_dir/guest-poc.sh -> /lab/poc
  payload_dir/*                  -> /lab/<name>
Writes <workdir>/boot.cpio.
"""
import os, stat, sys, collections
from pathlib import Path

W, G, P, K = (Path(a) for a in sys.argv[1:5])
R = W / 'rootfs'
meta = (W / 'metadata').read_text().split('----------\n', 1)[1]
rows = [dict(line.split(' = ', 1) for line in x.splitlines() if ' = ' in line) for x in meta.split('\n\n') if x.startswith('Path = ')]


def mode(s):
    result = dict(zip('d-lp', [stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK, stat.S_IFIFO]))[s[0]]
    for i, c in enumerate(s[1:]):
        if c in 'rwxst':
            result |= (1 << (8 - i))
        if c in 'sStT':
            result |= (1 << (11 - i // 3))
    return result


def put(f, name, data=b'', mode=0o100644, uid=0, gid=0, mt=0, major=0, minor=0):
    name = os.fsencode(name) + b'\0'
    hdr = [put.ino, mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, mt, len(data), 0, 0, major, minor, len(name), 0]
    put.ino += 1
    f.write(b'070701' + ''.join('%08x' % (n & 0xffffffff) for n in hdr).encode() + name)
    f.write(b'\0' * (-f.tell() % 4))
    f.write(data)
    f.write(b'\0' * (-f.tell() % 4))


put.ino = 1


def finish(f):
    put(f, 'TRAILER!!!', mode=0)
    f.write(b'\0' * (-f.tell() % 512))


count = collections.Counter()
with (W / 'boot.cpio').open('wb') as f:
    for row in sorted(rows, key=lambda r: (r['Path'].count('/'), r['Path'])):
        n = row['Path']
        assert not n.startswith('/') and '..' not in Path(n).parts
        typ = row['Mode'][0]
        count[typ] += 1
        if typ in 'bc':
            assert n.startswith('dev/')
            continue  # guest devtmpfs provides the device nodes
        p = R / n
        assert p.parent.resolve() == R.resolve() or p.parent.resolve().is_relative_to(R.resolve())
        if typ == '-':
            assert p.is_file() and not p.is_symlink(), n
            data = p.read_bytes()
            assert len(data) == int(row['Size']), n
        elif typ == 'l':
            data = os.fsencode(os.readlink(p))
        else:
            data = b''
        mt = int(p.lstat().st_mtime) if typ != 'p' else 0
        put(f, n, data, mode(row['Mode']), int(row['User']), int(row['Group']), mt)
    put(f, 'dev/console', mode=0o020600, major=5, minor=1)
    put(f, 'lab', mode=0o040755)
    for mod in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net', 'virtio-rng', 'virtio_console'):
        put(f, 'lab/' + mod + '.ko', (K / (mod + '.ko')).read_bytes())
    put(f, 'lab/init', (G / 'guest-init.sh').read_bytes(), 0o100755)
    put(f, 'lab/poc', (G / 'guest-poc.sh').read_bytes(), 0o100755)
    for item in sorted(P.iterdir()):
        put(f, 'lab/' + item.name, item.read_bytes(), 0o100644)
    finish(f)
print('Ext2 entry types:', dict(count), '(guest devtmpfs replaces static device nodes)')
print('initramfs bytes', (W / 'boot.cpio').stat().st_size)
