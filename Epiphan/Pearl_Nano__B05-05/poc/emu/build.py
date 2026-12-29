#!/usr/bin/env python3
"""Build a disposable MBR "SD card" that looks like an installed Pearl Nano.

  p1  ext4, mounted by the vendor initramfs as /boot: the files of the original .bfrm (minus rootfs.sfs)
      plus the two crafted packages under poc/
  p2  the original rootfs.sfs written raw (the vendor initramfs mounts it as the root filesystem)

Only unprivileged file operations are used; QEMU opens the image with snapshot=on, so nothing persists.
Environment: B05_WORK (scratch dir with pkg/ and poc/). Needs mkfs.ext4 on the host.
"""
from pathlib import Path
import os
import shutil
import struct
import subprocess

w = Path(os.environ.get('B05_WORK', '_work'))
M = 1 << 20
P1_START, P1_SIZE, P2_START, P2_SIZE = 4, 512, 524, 412      # MiB; p1 must hold the stock files,
#                                                             the crafted packages and a second copy of the package during the install

boot = w / 'boot'
if boot.exists():
    shutil.rmtree(boot)
(boot / 'poc').mkdir(parents=True)
for name in ['BOOT.BIN', 'image.ub', 'VERSIONS', 'uEnv.txt', 'md5sum', 'up2date.pre']:
    shutil.copyfile(w / 'pkg' / name, boot / name)
for name in ['control.bfrm', 'evil.bfrm']:
    shutil.copyfile(w / 'poc' / name, boot / 'poc' / name)
for p in boot.rglob('*'):
    p.chmod(0o664 if p.is_file() else 0o755)

img = w / 'p1.ext4'
with img.open('wb') as f:
    f.truncate(P1_SIZE * M)
subprocess.run(['mkfs.ext4', '-q', '-F', '-L', 'EPIPHAN_BOOT', '-O', '^orphan_file,^metadata_csum_seed',
                '-d', str(boot), str(img)], check=True)

mbr = bytearray(512)
mbr[510:] = b'\x55\xaa'
disk = w / 'sd.img'
with disk.open('wb') as d:
    d.truncate(1024 * M)        # QEMU's SD card model only accepts power-of-2 sizes
    for i, (start, size, src) in enumerate([(P1_START, P1_SIZE, img), (P2_START, P2_SIZE, w / 'pkg' / 'rootfs.sfs')]):
        assert src.stat().st_size <= size * M, src
        struct.pack_into('<B3sB3sII', mbr, 446 + i * 16, 0, b'\xfe\xff\xff', 0x83, b'\xfe\xff\xff',
                         start * 2048, size * 2048)
        d.seek(start * M)
        with src.open('rb') as f:
            shutil.copyfileobj(f, d)
        print('mmcblk0p%d start=%d MiB size=%d MiB src=%s (%d bytes)' % (i + 1, start, size, src.name, src.stat().st_size))
    d.seek(0)
    d.write(mbr)
img.unlink()
print('sd.img bytes:', disk.stat().st_size)
