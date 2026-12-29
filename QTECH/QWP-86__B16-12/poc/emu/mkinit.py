#!/usr/bin/env python3
"""Build the lab initramfs (uncompressed newc CPIO, regular user) for the B16-12 full-system emulation.

The archive is the vendor rootfs exactly as extracted from the SquashFS (every regular file,
symlink, mode and timestamp), plus the lab-only entries below. No vendor file is modified.

  dev/console                 5:1 character device (cannot be created by unsquashfs as non-root)
  lib/preinit/01_lab_board    sets /tmp/sysinfo/board_name=qtech,qwp-86 (no vendor DTB on QEMU virt)
  lab-factory.bin, S14labfactory  guest-only mock of the `factory` MTD so selfupgrade2.lua starts
  lab/www/*.bin               images served by a stand-in controller inside the guest
  lab/poc.sh, etc/rc.d/S01labpoc   PoC, started in the background by rcS, logs to the serial console

usage: mkinit.py <rootfs> <poc_dir> <forged.bin> <vendor.bin> <out.cpio>   (uncompressed newc)
"""
import hashlib
import os
import pathlib
import stat
import sys

r, poc, forged, vendor, out = sys.argv[1:6]
r = pathlib.Path(os.path.abspath(r))
blob = bytearray()
ino = 0


def put(name, bits, data=b'', major=0, minor=0, timestamp=0):
    global ino
    ino += 1
    name = os.fsencode(name) + b'\0'
    fields = [ino, bits, 0, 0, 2 if stat.S_ISDIR(bits) else 1, timestamp, len(data),
              0, 0, major, minor, len(name), 0]
    blob.extend(b'070701' + ''.join(f'{v:08x}' for v in fields).encode() + name)
    blob.extend(b'\0' * (-len(blob) % 4))
    blob.extend(data)
    blob.extend(b'\0' * (-len(blob) % 4))


def tree(d):
    for p in sorted(d.iterdir()):
        s = p.lstat()
        name = str(p.relative_to(r))
        if stat.S_ISDIR(s.st_mode):
            put(name, s.st_mode, timestamp=int(s.st_mtime))
            tree(p)
        elif stat.S_ISLNK(s.st_mode):
            put(name, s.st_mode, os.fsencode(os.readlink(p)), timestamp=int(s.st_mtime))
        elif stat.S_ISREG(s.st_mode):
            put(name, s.st_mode, p.read_bytes(), timestamp=int(s.st_mtime))
        else:
            raise SystemExit(f'unexpected file type: {p}')


tree(r)
put('dev/console', stat.S_IFCHR | 0o600, major=5, minor=1)
put('lab', stat.S_IFDIR | 0o755)
put('lab/www', stat.S_IFDIR | 0o755)

put('lab/poc.sh', 0o100755, open(os.path.join(poc, 'guest_poc.sh'), 'rb').read())
# rcS runs S* scripts one after another and waits for each one: only start the PoC here.
put('etc/rc.d/S01labpoc', 0o100755, b'#!/bin/sh\n( /lab/poc.sh ) </dev/null >/dev/console 2>&1 &\nexit 0\n')
put('etc/rc.d/S99zzlabend', 0o100755, b'#!/bin/sh\necho "==LAB RC_END==" >/dev/console\n')
put('lib/preinit/01_lab_board', 0o100644, b"""lab_board() {
    mkdir -p /tmp/sysinfo
    echo 'qtech,qwp-86' >/tmp/sysinfo/board_name
    echo 'QTech QWP-86 (QEMU virt)' >/tmp/sysinfo/model
}
boot_hook_add preinit_main lab_board
""")

# ---- guest-only factory MTD mock (the two offsets are read by selfupgrade2.lua:158,185) ----
part = bytearray(65536)
part[0x1010:0x1010 + 15] = b'LABB16120000001'
part[0x1020:0x1026] = bytes.fromhex('025400161202')
put('lab-factory.bin', 0o100444, bytes(part))
put('etc/rc.d/S14labfactory', 0o100755, b"""#!/bin/sh
# Only on the isolated emulated board. Never replace a real MTD.
exec >/dev/console 2>&1
[ -f /lab-factory.bin ] && [ -f /proc/mtd ] && [ ! -e /dev/mtd0 ] || exit 1
grep -q '^mtd' /proc/mtd && exit 1
echo '==LAB synthetic factory for this VM only=='
echo 'dev:    size   erasesize  name' >/tmp/lab-mtd
echo 'mtd0: 00010000 00010000 "factory"' >>/tmp/lab-mtd
mount -o bind /tmp/lab-mtd /proc/mtd || exit 1
ln -s /lab-factory.bin /dev/mtd0 || exit 1
""")

for src, name in ((forged, 'poc-forged.bin'), (vendor, 'vendor.bin')):
    put('lab/www/' + name, 0o100644, open(src, 'rb').read())

put('TRAILER!!!', 0)
blob.extend(b'\0' * (-len(blob) % 512))
# The OpenWrt armsr kernel has no initramfs gzip support: write the uncompressed newc archive.
data = bytes(blob)
open(out, 'wb').write(data)
print('entries', ino, 'newc bytes', len(data), 'sha256', hashlib.sha256(data).hexdigest())
