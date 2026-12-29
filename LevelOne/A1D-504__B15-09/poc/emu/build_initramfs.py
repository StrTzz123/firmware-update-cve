#!/usr/bin/env python3
"""Build the guest initramfs for the B15-09 PoC from the vendor rootfs (UBIFS volume inside the UBI image).

usage: python3 -I build_initramfs.py <rootfs_hi3516a_2k_128k_64M.img> <extracted_ubifs_dir> <kernel_dir> <this script's dir> <out.cpio.gz> [<PoC upload package>]

Every vendor file is taken byte-for-byte from the UBIFS image with the mode/uid/gid of its UBIFS inode
(same method as emulation_evidence/initramfs.py). Lab additions - emulation only, none of them vendor code:

  /lab/labinit, /lab/poc_*.sh, /lab/*.ko     QEMU virt bring-up (rdinit), state helpers, kernel modules
  nandwrite / flash_eraseall                 the vendor NAND tools in the copy (bin/nandwrite, usr/sbin/nandwrite,
                                             usr/sbin/flash_eraseall) are REPLACED by the stubs in stub/: the
                                             virt board has no NAND flash. The stubs only record the target
                                             partition, the byte count and the SHA-256 of what the vendor updater
                                             hands to them, and exit 0 (success), like the real tools on a camera.
                                             The vendor fw_printenv / fw_setenv are kept (they fail on /dev/mtd1
                                             exactly as on the emulated board).
  /etc/hosts, /etc/nsswitch.conf              resolve the vendor download host name to the stand-in server
                                             (lab stand-in for the DNS / ARP redirection of an on-path attacker;
                                             run the VM inside a route-less network namespace, see run_vm_poc.py)

Unchanged vendor code that matters here: usr/sbin/aistreamer, etc/init.d/{firmware,bootloader,auto_check_new_fw,
fw_auto_upgrade}, etc/default/default.conf, bin/busybox, usr/bin/fw_printenv.
"""
import gzip, os, stat, sys
from pathlib import Path
from ubireader.ubi import ubi
from ubireader.ubifs import ubifs, walk
from ubireader.ubi_io import ubi_file, leb_virtual_file

img, root, kernel, here, dest = sys.argv[1:6]
root, kernel, here = Path(root), Path(kernel), Path(here)
STUBS = {'nandwrite': (here / 'stub/nandwrite').read_bytes(), 'flash_eraseall': (here / 'stub/flash_eraseall').read_bytes()}
EXTRA = {'10.0.2.2 download.acti.com\n': 'etc/hosts', 'hosts: files dns\n': 'etc/nsswitch.conf'}
STANDIN = next(iter(EXTRA)).split()[0]

src = ubi_file(img, 131072, 0)
u = ubi(src)
vol = u.images[0].volumes['ubifs']
fs = ubifs(leb_virtual_file(u, vol.get_blocks(u.blocks)))
inodes, bad = {}, []
walk.index(fs, fs.master_node.root_lnum, fs.master_node.root_offs, inodes, bad)
assert not bad, bad
records = {}
def visit(num, prefix):
    for de in inodes[num].get('dent', []):
        assert de.name not in ('', '.', '..') and '/' not in de.name
        p = prefix + de.name
        n = inodes[de.inum]['ino']
        records[p] = n
        if stat.S_ISDIR(n.mode):
            visit(de.inum, p + '/')
visit(1, '')
src.close()
print('UBIFS entries:', len(records))
EXTRA = {(STANDIN if p == 'etc/hosts' else 'hosts: files dns\n'): p for p in EXTRA.values()}

f = gzip.open(dest, 'wb', compresslevel=1)
seq = 0
def chunk(data):
    f.write(data)
    f.write(b'\0' * (-len(data) % 4))
def add(name, mode, data=b'', uid=0, gid=0, major=0, minor=0, mtime=0):
    global seq
    seq += 1
    name = os.fsencode(name) + b'\0'
    info = (seq, mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, mtime, len(data), 0, 0, major, minor, len(name), 0)
    chunk(b'070701' + b''.join(b'%08x' % v for v in info) + name)
    chunk(data)

replaced, skipped = [], []
for name, ino in sorted(records.items()):
    base = name.rsplit('/', 1)[-1]
    if stat.S_ISREG(ino.mode) and base in STUBS:          # vendor NAND tool -> lab stub
        add(name, 0o100755, STUBS[base], ino.uid, ino.gid)
        replaced.append('%s (vendor %d bytes -> lab stub)' % (name, ino.size))
        continue
    path = root / name
    st = path.lstat()
    mode = ino.mode
    assert stat.S_IFMT(mode) == stat.S_IFMT(st.st_mode), name
    if stat.S_ISLNK(mode):
        data = os.fsencode(os.readlink(path))
    elif stat.S_ISREG(mode):
        data = path.read_bytes()
        assert len(data) == ino.size, name
    else:
        assert stat.S_ISDIR(mode), name
        data = b''
    add(name, mode, data, ino.uid, ino.gid, mtime=int(st.st_mtime))
for data, name in EXTRA.items():
    if name in records:
        skipped.append(name)
    add(name, 0o100644, data.encode())
add('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
add('dev/null', stat.S_IFCHR | 0o666, major=1, minor=3)
add('lab', 0o040755)
for mod in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
    add('lab/' + mod + '.ko', 0o100644, (kernel / 'modules' / (mod + '.ko')).read_bytes())
for script in ('labinit', 'poc_net.sh', 'poc_state.sh', 'poc_auto.sh', 'poc_upload.sh'):
    add('lab/' + script, 0o100755, (here / 'guest' / script).read_bytes())
if len(sys.argv) > 6:                                   # optional: the PoC upload package, carried in at /lab/pkg
    add('lab/pkg', 0o040755)
    add('lab/pkg/' + Path(sys.argv[6]).name, 0o100644, Path(sys.argv[6]).read_bytes())
add('TRAILER!!!', 0)
f.close()
print('vendor files kept unchanged:', len(records) - len(replaced))
for r in replaced:
    print('replaced by lab stub:', r)
for d, n in EXTRA.items():
    print('added /%s: %r%s' % (n, d, ' (vendor file already had it)' if n in skipped else ''))
print('newc', dest, Path(dest).stat().st_size, 'bytes (gzip)')
