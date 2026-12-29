"""Pack the extracted UBIFS rootfs plus the lab files into one newc initramfs.

Env: RF   extracted vendor rootfs (read-only, never modified)
     KDIR ~/datasets/kernels/arm_virt
     POC  this poc/ directory
     FW   vendor firmware image
argv[1]  output .cpio path
The only vendor-file change is the one-line QRTR workaround in etc/system/wait
(see run_emulation.sh); everything else is byte-identical to the firmware.
"""
from pathlib import Path
import itertools, os, stat, sys

root, kdir, poc, fw = [Path(os.environ[k]) for k in ('RF', 'KDIR', 'POC', 'FW')]
serial = itertools.count(1)
stream = open(sys.argv[1], 'wb')


def pad(n):
    stream.write(b'\0' * (-stream.tell() % n))


def record(name, mode, body=b'', dev=(0, 0)):
    name = os.fsencode(name) + b'\0'
    fields = (next(serial), mode, 0, 0, 2 if stat.S_ISDIR(mode) else 1, 0, len(body), 0, 0, *dev, len(name), 0)
    stream.write(b'070701' + ''.join('%08x' % x for x in fields).encode() + name)
    pad(4)
    stream.write(body)
    pad(4)


def subtree(base):
    for p in sorted(base.iterdir()):
        name = p.relative_to(root).as_posix()
        mode = p.lstat().st_mode
        if stat.S_ISLNK(mode):
            record(name, mode, os.fsencode(os.readlink(p)))
        elif stat.S_ISDIR(mode):
            record(name, mode)
            subtree(p)
        elif stat.S_ISREG(mode):
            data = p.read_bytes()
            if name == 'etc/system/wait':
                # QEMU virt has no QRTR subsystem: a foreground qrtr-ns never returns
                # and blocks the vendor init chain. Run it in the background instead.
                assert data.count(b'\n/usr/sbin/qrtr-ns\n') == 1
                data = data.replace(b'\n/usr/sbin/qrtr-ns\n', b'\n/usr/sbin/qrtr-ns &\n')
            record(name, mode, data)
        else:
            raise ValueError(name)


subtree(root)
assert not (root / 'lab').exists()
for n, maj, minor in [('console', 5, 1), ('null', 1, 3), ('ttyAMA0', 204, 64)]:
    record('dev/' + n, stat.S_IFCHR | 0o600, dev=(maj, minor))
record('lab', 0o40755)
for m in ['virtio_mmio', 'failover', 'net_failover', 'virtio_net']:
    record('lab/' + m + '.ko', 0o100644, (kdir / 'modules' / (m + '.ko')).read_bytes())
record('lab/init', 0o100755, (poc / 'init.sh').read_bytes())
record('lab/poc.sh', 0o100755, (poc / 'poc_guest.sh').read_bytes())
record('lab/poc', 0o40755)
record('lab/poc/lighttpd-attacker.conf', 0o100644, (poc / 'lighttpd-attacker.conf').read_bytes())
record('lab/poc/orig.img', 0o100644, fw.read_bytes())
# 4-byte UBIFS node CRC the in-guest PoC stamps over the /etc/version data node header
# (busybox has no crc32 tool); identical to what forge_image.py computes on the host.
sys.dont_write_bytecode = True
sys.path.insert(0, str(poc))
import forge_image, struct
img = bytearray(fw.read_bytes())
node, nlen = forge_image.find_version_node(img, b'1.0.11.208937')
img[node + 48:node + 48 + 13] = b'1.0.11.208938'
record('lab/poc/ver-node-crc.bin', 0o100644, struct.pack('<I', forge_image.ubifs_node_crc(img[node:node + nlen])))
record('TRAILER!!!', 0)
pad(512)
stream.close()
print('newc bytes', os.path.getsize(sys.argv[1]), 'entries', next(serial) - 2)
