#!/usr/bin/env python3
"""Place files on the update partition (p4) of the emulated eMMC image and/or read the update logs
that the vendor initramfs wrote to the log partition (p3).  Needs the host tool debugfs (e2fsprogs).

usage:
  e2e_put_update_files.py put  <disk.img> <file> [<file> ...]   copy files onto p4 (as if delivered
                                                                  by the web upload / OTA / recovery media)
  e2e_put_update_files.py ls   <disk.img>                        list p4 and p3/update-logs
  e2e_put_update_files.py logs <disk.img> <out_dir>              copy p3/update-logs/*.log to out_dir
No mounting and no root needed: the partition is carved out of the image, edited with debugfs and
written back.
"""
import os
import struct
import subprocess
import sys

SS = 512


def parts(disk):
    mbr = open(disk, "rb").read(SS)
    out = []
    for i in range(4):
        e = mbr[446 + 16 * i:446 + 16 * (i + 1)]
        lba, n = struct.unpack_from("<II", e, 8)
        if e[4] not in (0x00, 0x05, 0x0F, 0x85):     # skip empty and extended entries
            out.append((lba, n))
    return out


def carve(disk, idx, tmp):
    lba, n = parts(disk)[idx]
    with open(disk, "rb") as s, open(tmp, "wb") as d:
        s.seek(lba * SS)
        left = n * SS
        while left:
            b = s.read(min(16 << 20, left))
            if not b:
                break
            d.write(b)
            left -= len(b)
    return lba, n


def writeback(disk, idx, tmp):
    lba, n = parts(disk)[idx]
    with open(tmp, "rb") as s, open(disk, "r+b") as d:
        d.seek(lba * SS)
        left = n * SS
        while left:
            b = s.read(min(16 << 20, left))
            if not b:
                break
            d.write(b)
            left -= len(b)


def dbg(img, cmd, write=False, raw=False):
    kw = dict(stdout=subprocess.PIPE, stderr=subprocess.DEVNULL if raw else subprocess.STDOUT)
    r = subprocess.run(["debugfs"] + (["-w"] if write else []) + ["-R", cmd, img], **kw)
    return r.stdout.decode(errors="replace") if raw else r.stdout.decode(errors="replace")


cmd, disk = sys.argv[1], sys.argv[2]
p4, p3 = disk + ".p4.tmp", disk + ".p3.tmp"
if cmd == "put":
    carve(disk, 3, p4)
    for f in sys.argv[3:]:
        name = os.path.basename(f)
        dbg(p4, "rm /%s" % name, True)                     # ignore "not found" on a fresh partition
        print(name, "-> p4:", dbg(p4, "write %s %s" % (os.path.abspath(f), name), True).strip().splitlines()[-1])
    writeback(disk, 3, p4)
    os.remove(p4)
elif cmd in ("ls", "logs"):
    carve(disk, 3, p4)
    carve(disk, 2, p3)
    print("p4 (update partition):"); print(dbg(p4, "ls -l /").strip())
    print("p3 (data partition) /update-logs:"); print(dbg(p3, "ls -l /update-logs").strip())
    if cmd == "logs":
        out = sys.argv[3]
        os.makedirs(out, exist_ok=True)
        for l in dbg(p3, "ls /update-logs").splitlines():
            t = l.split()
            if not t or l.startswith("debugfs") or not t[-1].endswith(".log"):
                continue
            name = t[-1]
            text = dbg(p3, "cat /update-logs/%s" % name, raw=True)
            open(os.path.join(out, name), "wb").write(text.encode("latin1"))
            print("saved", os.path.join(out, name), len(text), "bytes")
    os.remove(p4); os.remove(p3)
else:
    sys.exit(__doc__)
