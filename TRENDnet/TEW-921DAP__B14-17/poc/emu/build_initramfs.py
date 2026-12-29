#!/usr/bin/env python3
"""Build an uncompressed newc initramfs for the full-system emulation of B14-17.

The vendor rootfs (and the Wi-Fi volume) are packed unmodified as the RAM root; a /rom copy is added
because vendor init scripts read it. The helper static BusyBox, the PoC scripts and the test images
live under /lab only (nothing in the vendor tree is replaced or patched). Device nodes 5:1 and 1:3
are created as CPIO records so no root privileges are needed on the host.

usage: python3 -I build_initramfs.py <work_dir> <out.cpio> <scripts_dir> <images_dir> [autofw]
  work_dir holds rootfs/, wifi_fw/, dl/bb/bin/busybox
"""
import os
import stat
import sys
from pathlib import Path

w, out, scripts, images = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
number = 0
z = out.open('wb')


def entry(name, mode, data=b'', major=0, minor=0, mtime=0):
    global number
    number += 1
    nb = os.fsencode(name) + b'\0'
    vals = [number, mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 0, major, minor, len(nb), 0]
    z.write(b'070701' + b''.join(b'%08x' % v for v in vals) + nb)
    z.write(b'\0' * ((-(110 + len(nb))) % 4))
    z.write(data)
    z.write(b'\0' * ((-len(data)) % 4))


def tree(path, prefix, skip=()):
    for p in sorted(path.iterdir()):
        target = prefix + p.name
        if target in skip:
            continue
        st = p.lstat()
        mode = st.st_mode
        data = b''
        if stat.S_ISLNK(mode):
            data = os.fsencode(os.readlink(p))
        elif stat.S_ISREG(mode):
            data = p.read_bytes()
        elif not stat.S_ISDIR(mode):
            raise ValueError(p)
        entry(target, mode, data, mtime=int(st.st_mtime))
        if stat.S_ISDIR(mode):
            tree(p, target + '/', skip)


root = w / 'rootfs'
tree(root, '')
entry('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
entry('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
tree(root, 'rom/', ('rom/rom',))
entry('lib/firmware/IPQ6018', stat.S_IFDIR | 0o755)
entry('lib/firmware/IPQ6018/WIFI_FW', stat.S_IFDIR | 0o755)
tree(w / 'wifi_fw', 'lib/firmware/IPQ6018/WIFI_FW/')
entry('lab', stat.S_IFDIR | 0o755)
entry('lab/busybox', stat.S_IFREG | 0o755, (w / 'dl/bb/bin/busybox').read_bytes())
entry('lab/hook', stat.S_IFDIR | 0o755)
entry('lab/hook/sysupgrade', stat.S_IFREG | 0o755, (scripts / 'hook_sysupgrade.sh').read_bytes())
for s in ('early.sh', 'poc.sh'):
    entry('lab/' + s, stat.S_IFREG | 0o755, (scripts / s).read_bytes())
entry('lab/fw', stat.S_IFDIR | 0o755)
for name in ('official.bin', 'evil_fit.bin', 'tampered_nocrc.bin', 'badhwid.bin'):
    entry('lab/fw/' + name, stat.S_IFREG | 0o644, (images / name).read_bytes())
if len(sys.argv) > 5 and sys.argv[5] == 'autofw':        # second boot: only the auto-update PoC
    entry('lab/mode_autofw', stat.S_IFREG | 0o644, b'sysupgrade --test steps already recorded in run1\n')
entry('TRAILER!!!', 0)
z.close()
print('packed', number, 'newc records, bytes', out.stat().st_size)
