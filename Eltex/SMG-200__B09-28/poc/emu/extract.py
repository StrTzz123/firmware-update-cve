#!/usr/bin/env python3
"""B09-28 / Eltex SMG-200: unpack the vendor package into a work directory (stdlib only).

usage: extract.py <firmware.bin> <work_dir>

Creates
  <work>/pk/image/*            outer package contents (gzip -> tar)
  <work>/disk                  smg200_initrd without the 64-byte uImage header, gunzipped (ext2)
  <work>/payload/fs, fs_upd    application filesystems (smg200_fs / smg200_fs_upd: gzip -> tar)
  <work>/rootfs/<path>         the few files needed for static verification (debugfs dump)
"""
import gzip, os, shutil, subprocess, sys, tarfile
from pathlib import Path

fw = Path(sys.argv[1])
W = Path(sys.argv[2])
pk = W / "pk"
rootfs = W / "rootfs"
for d in (pk, W / "payload", rootfs):
    d.mkdir(parents=True, exist_ok=True)

with tarfile.open(fw, mode="r:gz") as t:
    for m in t.getmembers():
        name = m.name.lstrip("./")
        if not name.startswith("image/") or not m.isfile():
            continue
        dst = pk / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        with t.extractfile(m) as s, open(dst, "wb") as o:
            shutil.copyfileobj(s, o)
        os.chmod(dst, 0o644)

img = pk / "image"
for f in sorted(img.iterdir()):
    print("%10d  %s" % (f.stat().st_size, f.name))

# rootfs (ext2) image: drop the 64-byte uImage header, gunzip
with open(img / "smg200_initrd", "rb") as f:
    hdr = f.read(64)
    print("initrd uImage header: magic=%08x" % int.from_bytes(hdr[0:4], "big"))
    with gzip.GzipFile(fileobj=f) as g, open(W / "disk", "wb") as o:
        shutil.copyfileobj(g, o)
print("disk (ext2) bytes:", (W / "disk").stat().st_size)

for x in ("fs", "fs_upd"):
    with gzip.open(img / ("smg200_%s" % x), "rb") as g, tarfile.open(fileobj=g, mode="r|") as t:
        t.extractall(W / "payload", filter="data")
print("payload/fs entries:", len(list((W / "payload/fs").iterdir())))

WANT = [
    "usr/local/scripts/test_firmware", "usr/local/scripts/get_firmware",
    "usr/local/scripts/upd_bootloader", "usr/local/scripts/get_bootloader",
    "usr/local/scripts/getapp", "usr/local/scripts/check_firmware_version",
    "etc/init.d/rcS", "etc/init.d/rc.emmc", "etc/init.d/rc.params", "etc/init.d/rc.restore",
    "etc/init.d/interfaces", "etc/inittab", "etc/config/network", "etc/config/cfg.yaml",
    "etc/shadow", "bin/bootloader", "usr/bin/bootloader",
]
have = set()
for p in WANT:
    dst = rootfs / p
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["debugfs", "-R", "dump /%s %s" % (p, dst), str(W / "disk")],
                       stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode == 0 and dst.exists() and dst.stat().st_size:
        have.add(p)
        print("dumped /%s (%d B)" % (p, dst.stat().st_size))
    else:
        dst.unlink(missing_ok=True)
        print("MISSING /%s: %s" % (p, r.stderr.strip().splitlines()[-1] if r.stderr.strip() else "?"))
# scripts directory listing, to see what else ships in /usr/local/scripts
r = subprocess.run(["debugfs", "-R", "ls -l /usr/local/scripts", str(W / "disk")],
                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
(W / "local_scripts.lst").write_text(r.stdout)
print(r.stdout)
