#!/usr/bin/env python3
"""Build a newc archive as a regular user. Never follow guest symlinks."""
from pathlib import Path
import os, stat, sys, gzip, hashlib
out = Path(__file__).resolve().parent
w = out.parent / '_work'
r = w / 'rootfs'
mode = sys.argv[1]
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
print('rootfs inodes including . and console:', ino+1)
if mode != 'vendor':
    observer=((out/'attempt-early' if mode.startswith('attempt-') else out)/'observe.sh').read_bytes()
    if mode == 'fixture':
        observer=observer.replace(b'echo "==B16 ENDBOARD=="',b'echo "==B16 ENDBOARD=="\n        /lab-report')
    put('etc/rc.d/S01labobserve', 0o100755, observer)
    put('etc/rc.d/S99zzlabend', 0o100755, b'#!/bin/sh\necho "==B16 RC_END==" >/dev/console\n')
    put('lib/preinit/01_lab_board', 0o100644, b"""lab_board() {
    mkdir -p /tmp/sysinfo
    echo 'qtech,qwp-86' >/tmp/sysinfo/board_name
    echo 'QTech QWP-86 (QEMU virt)' >/tmp/sysinfo/model
}
boot_hook_add preinit_main lab_board
""")
if mode == 'fixture':
    # Guest-only mock. The two read offsets come from the firmware's selfupgrade2.lua.
    part=bytearray(65536)
    sn=b'LABB16120000001'
    assert len(sn)==15
    part[0x1010:0x1010+15]=sn
    part[0x1020:0x1026]=bytes.fromhex('025400161202')
    put('lab-factory.bin',0o100444,bytes(part))
    put('etc/rc.d/S14labfactory',0o100755,b"""#!/bin/sh
# Only on the isolated emulated board. Never replace a real MTD.
exec >/dev/console 2>&1
[ -f /lab-factory.bin ] && [ -f /proc/mtd ] && [ ! -e /dev/mtd0 ] || exit 1
grep -q '^mtd' /proc/mtd && exit 1
echo '==B16 synthetic factory for this VM only=='
echo 'dev:    size   erasesize  name' >/tmp/lab-mtd
echo 'mtd0: 00010000 00010000 "factory"' >>/tmp/lab-mtd
mount -o bind /tmp/lab-mtd /proc/mtd || exit 1
ln -s /lab-factory.bin /dev/mtd0 || exit 1
cat /proc/mtd
""")
    put('lab-report',0o100755,b"""#!/bin/sh
echo '==B16 FIRMWARE=='
ubus -t 4 call wimark.firmware2 status
ubus -t 4 call wimark.firmware2 info
echo '==B16 ENDFIRMWARE=='
""")
put('TRAILER!!!', 0)
blob.extend(b'\0' * (-len(blob)%512))
data=gzip.compress(bytes(blob), compresslevel=2, mtime=0)
(w/(mode+'.cpio.gz')).write_bytes(data)
print(mode, 'newc bytes',len(blob),'gzip bytes',len(data),'sha256',hashlib.sha256(data).hexdigest())
