#!/usr/bin/env python3
"""Read the evidence back out of the emulated SD card after a QEMU run (read-only).

Lists the card, extracts the small evidence files (vendor updater log, grub.conf, lab
snapshot) and hashes every firmware file in the boot slots / extraction directory.

usage: python3 -I extract_sd.py <sd.img> <out_dir> [<copy_dir>]
   <copy_dir>: also copy /bzImage and the initramfs from the card there (used as the
               -kernel/-initrd of the next boot, i.e. what GRUB would load).
"""
import hashlib
import os
import subprocess
import sys

img, out = sys.argv[1], sys.argv[2]
copy_dir = sys.argv[3] if len(sys.argv) > 3 else None
os.makedirs(out, exist_ok=True)
sd = os.path.join(out, "sd")
os.makedirs(sd, exist_ok=True)

listing = subprocess.run(["7z", "l", "-ba", img], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         text=True).stdout
names = {}
for line in listing.splitlines():
    parts = line.split(None, 5)
    if len(parts) == 6 and parts[0][:2] == "20" and not line[20:21] == "D":
        names[parts[5]] = int(parts[3])
open(os.path.join(out, "sd_listing.txt"), "w").write(listing)
print("files on the card: %d" % len(names))
for n in sorted(names):
    print("  %-55s %11d" % (n, names[n]))

SMALL = ["upgradefw.log", "boot/grub/grub.conf", "observed", "observed2", "POC_MARKER.txt",
         ".back_password", "nvram.ini"]
have = [s for s in SMALL if s in names or any(k.startswith(s + "/") for k in names)]
if have:
    subprocess.run(["7z", "x", "-y", "-o" + sd, img] + have, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)

BIG = ["bzImage", "core-image-minimal-initramfs-quark.cpio.gz", "modules-quark.tgz",
       "image-lspeed-quark.ext3", "bootp1/bzImage",
       "bootp1/core-image-minimal-initramfs-quark.cpio.gz", "bootp1/modules-quark.tgz",
       "bootp1/image-lspeed-quark.ext3", "tmp_fw/bzImage",
       "tmp_fw/core-image-minimal-initramfs-quark.cpio.gz", "tmp_fw/modules-quark.tgz",
       "tmp_fw/image-lspeed-quark.ext3"]
rows = []
for name in BIG:
    if name not in names:
        rows.append((name, "-", "absent"))
        continue
    p = subprocess.Popen(["7z", "x", "-so", img, name], stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    h = hashlib.sha256()
    n = 0
    while True:
        buf = p.stdout.read(1 << 20)
        if not buf:
            break
        h.update(buf)
        n += len(buf)
    p.wait()
    rows.append((name, names[name], h.hexdigest() if n == names[name] else "SHORT READ %d" % n))
with open(os.path.join(out, "sd_sha256.txt"), "w") as fh:
    for name, size, h in rows:
        line = "%-52s %11s  %s" % ("/media/realroot/" + name, size, h)
        print(line)
        fh.write(line + "\n")

if copy_dir:
    os.makedirs(copy_dir, exist_ok=True)
    subprocess.run(["7z", "x", "-y", "-o" + copy_dir, img, "bzImage",
                    "core-image-minimal-initramfs-quark.cpio.gz"], stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
    for f in sorted(os.listdir(copy_dir)):
        print("copied %-45s %10d  %s" % (f, os.path.getsize(os.path.join(copy_dir, f)),
                                         hashlib.sha256(open(os.path.join(copy_dir, f), "rb").read()).hexdigest()))
