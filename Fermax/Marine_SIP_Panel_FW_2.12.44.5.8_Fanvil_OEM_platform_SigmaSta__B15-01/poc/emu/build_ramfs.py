"""Merge unpacked trees at their firmware mountpoints into a disposable newc initramfs.

usage: python -I build_ramfs.py <trees_dir> <scripts_dir> <out.cpio>
  <trees_dir>/rootfs  -> /        (fs1: busybox, init, /webroot maintenance UI, /lib/libota.so)
  <trees_dir>/part2   -> /customer (fs2: demo.sh, bin/I10V)
  <trees_dir>/part3   -> /config  (fs3)
Only two start-up scripts are replaced by the variants in <scripts_dir>:
  etc/init.d/sigmastar_init.sh (skip NAND/UBI mounts) and customer/demo.sh (force the
  maintenance-key branch: postdetect=1 -> `httpd -h /webroot -p 8080 &`).
Every other file is the vendor byte content (mode bits kept).
"""
import os, stat, sys
from pathlib import Path

T, S, out_path = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
K = Path.home() / 'datasets/kernels/arm_virt'
REPLACED = {'etc/init.d/sigmastar_init.sh': 'sigmastar_init.sh',
            'customer/demo.sh': 'demo.sh'}
n = 0
out = out_path.open('wb')


def add(name, bits, data=b'', maj=0, minor=0, mtime=0):
    global n
    n += 1
    nm = os.fsencode(name) + b'\0'
    fields = (n, bits, 0, 0, 2 if stat.S_ISDIR(bits) else 1, mtime, len(data), 0, 0,
              maj, minor, len(nm), 0)
    out.write(b'070701' + b''.join(('%08x' % v).encode() for v in fields) + nm)
    out.write(b'\0' * (-out.tell() % 4))
    out.write(data)
    out.write(b'\0' * (-out.tell() % 4))


def walk(root, prefix):
    for p in sorted(root.iterdir()):
        name = prefix + p.name
        s = p.lstat()
        if stat.S_ISDIR(s.st_mode):
            add(name, s.st_mode, mtime=int(s.st_mtime))
            walk(p, name + '/')
        elif stat.S_ISLNK(s.st_mode):
            add(name, s.st_mode, os.fsencode(os.readlink(p)))
        elif stat.S_ISREG(s.st_mode):
            data = p.read_bytes()
            if name in REPLACED:
                data = (S / REPLACED[name]).read_bytes()
            add(name, s.st_mode, data, mtime=int(s.st_mtime))
        else:
            raise ValueError(name)


walk(T / 'rootfs', '')
walk(T / 'part2', 'customer/')
walk(T / 'part3', 'config/')
add('dev/console', stat.S_IFCHR | 0o600, b'', 5, 1)
add('dev/null', stat.S_IFCHR | 0o666, b'', 1, 3)
add('lab', stat.S_IFDIR | 0o755)
for mod in ['virtio_mmio', 'failover', 'net_failover', 'virtio_net', 'virtio-rng']:
    add('lab/' + mod + '.ko', stat.S_IFREG | 0o644, (K / 'modules' / (mod + '.ko')).read_bytes())
add('init', stat.S_IFREG | 0o755, (S / 'init.sh').read_bytes())
add('TRAILER!!!', 0)
out.write(b'\0' * (-out.tell() % 512))
out.close()
print(n, 'entries including trailer,', out_path.stat().st_size, 'bytes')
