#!/usr/bin/env python3
"""Build the B05-06 test disk: MBR + ext4 boot/config partition holding the stock firmware
files, the two crafted packages and the lab hook, followed by an empty root partition.

usage: python3 -I mkdisk.py <fwdir> <pocdir> <labdir> <workdir>
  fwdir  : directory with the extracted official members (VERSIONS grub.cfg md5sum linux rootfs.sfs
           bootlogo.ppm up2date.pre)
  pocdir : directory with b05-06-poc.bfrm and b05-06-control.bfrm
  labdir : directory with boot.cfg and lab.sh
  workdir: scratch directory (sata.raw and boot.ext4 are written here)
"""
import os
import shutil
import struct
import subprocess as sp
import sys
from pathlib import Path

fw, poc, lab, work = (Path(a) for a in sys.argv[1:5])
stage = work / "stage"
if stage.exists():
    shutil.rmtree(stage)
stage.mkdir(parents=True)
for name in ("VERSIONS", "grub.cfg", "md5sum", "linux", "rootfs.sfs", "bootlogo.ppm", "up2date.pre"):
    shutil.copy2(fw / name, stage / name)
for name in ("b05-06-poc.bfrm", "b05-06-control.bfrm"):
    shutil.copy2(poc / name, stage / name)
shutil.copy2(lab / "boot.cfg", stage / "boot.cfg")
shutil.copy2(lab / "lab.sh", stage / "b05-06-lab.sh")

mib = 1024 * 1024
boot_mb, root_mb = 1024, 256
boot = work / "boot.ext4"
with boot.open("wb") as f:
    f.truncate(boot_mb * mib)
sp.run(["mkfs.ext4", "-F", "-q", "-m", "0", "-O", "^orphan_file,^metadata_csum_seed",
        "-L", "EPIPHAN_BOOT", "-d", str(stage), str(boot)], check=True)

table = bytearray(512)
table[510:] = b"\x55\xaa"
for i, (start, size) in enumerate([(1, boot_mb), (1 + boot_mb, root_mb)]):
    struct.pack_into("<B3sB3sII", table, 446 + 16 * i, 0, b"\xfe\xff\xff", 0x83,
                     b"\xfe\xff\xff", start * 2048, size * 2048)
raw = work / "sata.raw"
with raw.open("wb") as d, boot.open("rb") as b:
    d.write(table)
    d.seek(mib)
    shutil.copyfileobj(b, d, 4 * mib)
    d.truncate((1 + boot_mb + root_mb) * mib)   # the blank root partition
print("sata.raw: partition1 = 1..%d MiB ext4 (EPIPHAN_BOOT, populated), partition2 = %d..%d MiB blank"
      % (1 + boot_mb, 1 + boot_mb, 1 + boot_mb + root_mb))
print(sp.run(["partx", "--show", str(raw)], capture_output=True, text=True).stdout.strip())
