#!/usr/bin/env python3
"""Assemble the initramfs for the QEMU boot: the vendor rootfs tree (unchanged, original modes and
owners taken from the SquashFS listing), plus a few lab helpers. No mknod needed, symlinks are not
followed. Same recipe as the Codex emulation pass (emulation_evidence/mkramfs.py), with poc.sh added.

usage: mkramfs.py --rootfs DIR --image SQUASHFS --lab DIR --modules DIR --out boot.cpio.gz [--unsquashfs PATH]
"""
import argparse
import gzip
import os
import re
import stat
import subprocess
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rootfs', required=True)
    ap.add_argument('--image', required=True, help='original ubi_rootfs SquashFS (for the mode/owner list)')
    ap.add_argument('--lab', required=True, help='directory with entry.sh, observe.sh, poc.sh')
    ap.add_argument('--modules', required=True, help='kernel modules dir (virtio*.ko for the armmp kernel)')
    ap.add_argument('--out', required=True)
    ap.add_argument('--unsquashfs', default=str(Path.home() / '.conda/envs/iotverify/bin/unsquashfs'))
    a = ap.parse_args()
    root, lab, modules = Path(a.rootfs), Path(a.lab), Path(a.modules)
    modes = {}
    for line in subprocess.check_output([a.unsquashfs, '-lln', a.image], text=True).splitlines():
        m = re.match(r'^(\S{10})\s+(\d+)/(\d+)\s+.*? squashfs-root/(.*)$', line)
        if not m:
            continue
        mode, uid, gid, name = m.groups()
        perms = sum(1 << (8 - i) for i, c in enumerate(mode[1:]) if c not in '-ST')
        for i, mask in ((3, 0o4000), (6, 0o2000), (9, 0o1000)):
            if mode[i] in 'sStT':
                perms |= mask
        modes[name.split(' -> ')[0]] = (perms, int(uid), int(gid))
    print('Original entries:', len(modes))
    seen = set()

    def entry(name, mode, data=b'', uid=0, gid=0, mtime=0, major=0, minor=0):
        assert name not in seen and not name.startswith('/') and '..' not in Path(name).parts, name
        seen.add(name)
        n = os.fsencode(name) + b'\0'
        fields = [len(seen), mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 0,
                  major, minor, len(n), 0]
        h = b'070701' + b''.join(b'%08x' % i for i in fields) + n
        out.write(h + b'\0' * (-len(h) % 4) + data + b'\0' * (-len(data) % 4))

    def tree(src, prefix):
        for f in sorted(os.scandir(src), key=lambda e: e.name):
            path = Path(f.path)
            s = f.stat(follow_symlinks=False)
            rel = path.relative_to(root).as_posix()
            mode, uid, gid = modes[rel]
            data = b''
            if stat.S_ISLNK(s.st_mode):
                data = os.fsencode(os.readlink(path))
            elif stat.S_ISREG(s.st_mode):
                data = path.read_bytes()
            else:
                assert stat.S_ISDIR(s.st_mode)
            entry(prefix + rel, stat.S_IFMT(s.st_mode) | mode, data, uid, gid, int(s.st_mtime))
            if stat.S_ISDIR(s.st_mode):
                tree(path, prefix)

    with gzip.open(a.out, 'wb', compresslevel=2) as out:
        tree(root, '')
        missing = sorted(set(modes) - seen)
        print('Unextracted entries:', missing)
        assert missing == ['dev/console'], missing
        entry('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
        entry('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
        entry('rom/etc', stat.S_IFDIR | 0o755)
        tree(root / 'etc', 'rom/')
        entry('lab', stat.S_IFDIR | 0o755)
        for f in ['entry.sh', 'observe.sh', 'poc.sh']:
            entry('lab/' + f, stat.S_IFREG | 0o755, (lab / f).read_bytes())
        for m in ['virtio_mmio', 'virtio_console', 'failover', 'net_failover', 'virtio_net']:
            entry('lab/' + m + '.ko', stat.S_IFREG | 0o644, (modules / (m + '.ko')).read_bytes())
        entry('etc/rc.d/S99zz_lab_end', stat.S_IFREG | 0o755, b'#!/bin/sh\ntouch /lab/rc-complete\n')
        entry('TRAILER!!!', 0)
    print('newc records:', len(seen), 'gzip bytes:', os.path.getsize(a.out))


if __name__ == '__main__':
    main()
