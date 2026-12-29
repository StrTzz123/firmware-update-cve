#!/usr/bin/env python3
"""Build a newc initramfs from the extracted B11-21 userland plus the PoC files.

usage: python3 -I make_initramfs.py <rootfs_dir> <guest_dir> <files_dir> <out.cpio.gz> [boot]

The optional 5th argument "boot" selects the forged-rootfs boot demo: the
rootfs is the one re-extracted from the forged image, /b11/poc.sh is
poc_boot.sh, and the virtio network modules are added (run_vm.py --net).

Guest-side shims (vendor ELF files are never touched):
  * etc/inittab            : ttyS0 -> ttyAMA0 (QEMU virt has no HiSilicon UART)
  * usr/bin/sh_lib.sh      : keep vendor HTTP port defaults when the HAL sysfs
                             entry is absent (no vendor kernel modules in QEMU)
  * sbin/modprobe          : stub that fails for the modules the substitute kernel lacks
  * b11/cat (first in PATH): answers /proc/board_type with "NVR302-08S-P8", which the
                             vendor HAL module provides on the real SoC; else /bin/cat
"""
import gzip
import os
import stat
import sys
from pathlib import Path

root, guest, files, out = (Path(a) for a in sys.argv[1:5])
GUARD = (b'SH_LIB_GetHttpAndHttpsPort()\n{\n'
         b'    if [ ! -r /sys/module/hal/parameters/gszPortCfg ]; then return 0; fi\n')
ino = 0
with gzip.open(out, 'wb', compresslevel=2) as fh:
    def put(name, md, data=b'', mtime=0, dev=(0, 0), nlink=None):
        global ino
        ino += 1
        name = os.fsencode(name) + b'\0'
        nl = nlink if nlink is not None else (2 if stat.S_ISDIR(md) else 1)
        vals = [ino, md, 0, 0, nl, int(mtime), len(data), 0, 0, *dev, len(name), 0]
        hdr = b'070701' + b''.join(b'%08x' % v for v in vals) + name
        fh.write(hdr + b'\0' * (-len(hdr) % 4))
        fh.write(data + b'\0' * (-len(data) % 4))

    def shim(rel, data):
        if rel == 'etc/inittab':
            assert data.count(b'ttyS0::respawn:-/bin/sh') == 1
            data = data.replace(b'ttyS0::respawn:-/bin/sh', b'ttyAMA0::respawn:-/bin/sh')
        elif rel == 'usr/bin/sh_lib.sh':
            marker = b'SH_LIB_GetHttpAndHttpsPort()\n{\n'
            assert data.count(marker) == 1
            data = data.replace(marker, GUARD)
        return data

    for p in sorted(root.rglob('*')):
        rel = str(p.relative_to(root))
        st = p.lstat()
        if stat.S_ISLNK(st.st_mode):
            data = os.fsencode(os.readlink(p))
        elif stat.S_ISREG(st.st_mode):
            data = shim(rel, p.read_bytes())
        elif stat.S_ISDIR(st.st_mode):
            data = b''
        else:
            raise ValueError(p)
        put(rel, st.st_mode, data, st.st_mtime)
    put('b11', stat.S_IFDIR | 0o755)
    boot = len(sys.argv) > 5 and sys.argv[5] == 'boot'      # forged-rootfs boot demo
    for name in ('bootstrap.sh', 'poc_boot.sh' if boot else 'poc.sh', 'modprobe.sh', 'cat.sh'):
        put('b11/' + ('cat' if name == 'cat.sh' else 'poc.sh' if name == 'poc_boot.sh' else name),
            stat.S_IFREG | 0o755, (guest / name).read_bytes())
    if boot:
        # network for the host-side connection to the planted listener (hostfwd only)
        kern = Path.home() / 'datasets/kernels/arm_virt/modules'
        for mod in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
            put('b11/' + mod + '.ko', stat.S_IFREG | 0o644, (kern / (mod + '.ko')).read_bytes())
    put('sbin/modprobe', stat.S_IFREG | 0o755, (guest / 'modprobe.sh').read_bytes())
    for p in sorted(files.iterdir()):
        put('b11/' + p.name, stat.S_IFREG | 0o644, p.read_bytes())
    put('dev/console', stat.S_IFCHR | 0o600, dev=(5, 1))
    put('dev/null', stat.S_IFCHR | 0o666, dev=(1, 3))
    put('TRAILER!!!', 0)
print(out, out.stat().st_size, 'bytes,', ino, 'entries')
