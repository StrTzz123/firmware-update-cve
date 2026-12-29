#!/usr/bin/env python3
"""Build the guest initramfs (newc cpio + gzip) for the B13-29 QEMU run.

usage: pack.py <rootfs_dir> <mode: vendor|evil> <out.cpio.gz>
env:   B13_WORK=<report_dir>/_work  (holds tools/bin/busybox, linux/ (Debian kernel modules), *.bin)

The vendor rootfs is taken unchanged (only the device nodes that a non-root
unsquashfs cannot create are missing; the guest uses devtmpfs).  Everything the
PoC needs is added under /lab and as /init.
"""
import gzip, os, stat, sys
from pathlib import Path

root, mode, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
work = Path(os.environ.get('B13_WORK', out.resolve().parent))
kmod = Path.home() / 'datasets/kernels/mipseb/modules'
deb = work / 'linux/lib/modules/4.19.0-21-4kc-malta/kernel'
here = Path(__file__).resolve().parent

ino = [0]
def add(f, name, m, data=b'', dev=(0, 0)):
    ino[0] += 1
    nm = name.encode() + b'\0'
    hdr = b'070701' + b''.join(b'%08X' % x for x in (
        ino[0], m, 0, 0, 1, 0, len(data), dev[0], dev[1], 0, 0, len(nm), 0))
    blob = hdr + nm
    blob += b'\0' * (-len(blob) % 4)
    blob += data + b'\0' * (-len(data) % 4)
    f.write(blob)

with gzip.GzipFile(filename=str(out), mode='wb', mtime=0, compresslevel=3) as f:
    add(f, '.', stat.S_IFDIR | 0o755)
    add(f, 'lab', stat.S_IFDIR | 0o755)
    for p in sorted(root.rglob('*')):
        name = p.relative_to(root).as_posix()
        m = p.lstat().st_mode
        if stat.S_ISLNK(m):
            add(f, name, m, os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(m):
            add(f, name, m, p.read_bytes())
        elif stat.S_ISDIR(m):
            add(f, name, m)
    for name, major, minor in [('console', 5, 1), ('null', 1, 3), ('ttyS0', 4, 64)]:
        add(f, 'dev/' + name, stat.S_IFCHR | 0o600, dev=(major, minor))
    for mod in ['mii.ko', 'pcnet32.ko']:
        add(f, 'lab/' + mod, stat.S_IFREG | 0o644, (kmod / mod).read_bytes())
    for mod in ['drivers/mtd/mtd', 'drivers/mtd/devices/mtdram', 'drivers/mtd/mtd_blkdevs',
                'drivers/mtd/mtdblock', 'drivers/mtd/devices/phram', 'net/llc/llc', 'net/802/stp', 'net/bridge/bridge',
                'drivers/net/dummy', 'net/netfilter/x_tables', 'net/netfilter/xt_tcpudp',
                'net/ipv4/netfilter/ip_tables', 'net/ipv4/netfilter/iptable_filter',
                'net/ipv4/netfilter/iptable_mangle']:
        add(f, 'lab/' + mod.rsplit('/', 1)[1] + '.ko', stat.S_IFREG | 0o644, (deb / (mod + '.ko')).read_bytes())
    add(f, 'lab/busybox', stat.S_IFREG | 0o755, (work / 'tools/bin/busybox').read_bytes())
    for n in (('vendor.bin',) if mode == 'vendor' else ()) + ('evil.bin',):
        add(f, 'lab/' + n, stat.S_IFREG | 0o644, (work / n).read_bytes())
    # one patched byte each: negative controls are produced inside the guest with dd conv=notrunc
        evil = (work / 'evil.bin').read_bytes()
        for off in (0x2918, 0x15FC62, 0x17FC62):
            add(f, 'lab/patch_%x.bin' % off, stat.S_IFREG | 0o644, bytes([evil[off] ^ 1]))
    for n in (('poc1.sh',) if mode == 'vendor' else ('poc3.sh',)):
        add(f, 'lab/' + n, stat.S_IFREG | 0o755, (here / n).read_bytes())
    add(f, 'lab/mode', stat.S_IFREG | 0o644, (mode + '\n').encode())
    add(f, 'init', stat.S_IFREG | 0o755, (here / 'init.sh').read_bytes())
    add(f, 'TRAILER!!!', 0)
    f.write(b'\0' * 512)
print(out, out.stat().st_size)
