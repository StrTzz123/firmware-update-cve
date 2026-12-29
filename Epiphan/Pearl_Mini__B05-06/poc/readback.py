#!/usr/bin/env python3
"""Read the two partitions of the B05-06 test disk back from the host after the VM has exited.

usage: readback.py <workdir> <outdir> <rootfs.sfs of the PoC package>
Prints the boot partition listing, the files the updater staged there, and compares the root
partition (written by the stock /init) with the rootfs image carried by the crafted package.
"""
import hashlib
import subprocess as sp
import sys
from pathlib import Path

work, out, sfs = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
boot_mb = 1024
part = work / "boot-readback.ext4"


def sha(f, n):
    h = hashlib.sha256()
    while n > 0:
        b = f.read(min(n, 4 * 1024 * 1024))
        if not b:
            raise ValueError("truncated disk")
        h.update(b)
        n -= len(b)
    return h.hexdigest()


def debugfs(cmd, name):
    r = sp.run(["debugfs", "-R", cmd, str(part)], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


size = sfs.stat().st_size
with sfs.open("rb") as f:
    expected = sha(f, size)
with (work / "sata.raw").open("rb") as f:
    f.seek((1 + boot_mb) * 1024 * 1024)
    actual = sha(f, size)
    f.seek(1024 * 1024)
    with part.open("wb") as dst:
        for _ in range(boot_mb):
            dst.write(f.read(1024 * 1024))

print("root partition /dev/sda2: first %d bytes compared" % size)
print("  rootfs.sfs inside the crafted package : sha256 %s" % expected)
print("  image written by the stock /init       : sha256 %s" % actual)
print("  root partition matches package rootfs :", actual == expected)
print()
print("boot partition /dev/sda1 after both boots (debugfs ls -l /):")
for line in sp.run(["debugfs", "-R", "ls -l /", str(part)], capture_output=True,
                   text=True).stdout.splitlines()[1:]:
    print("  " + line)
print()
for name in ("b05-06-poc-post-ran.txt", "up2date.post", "md5sum"):
    print("--- %s ---" % name)
    for line in debugfs("cat /%s" % name, name).splitlines():
        print("  " + line)
    print()
dump = work / "readback-bootlogo.ppm"
sp.run(["debugfs", "-R", "dump /bootlogo.ppm %s" % dump, str(part)], capture_output=True)
print("bootlogo.ppm staged in /boot by up2date: size %d md5 %s" % (
    dump.stat().st_size, hashlib.md5(dump.read_bytes()).hexdigest()))
