#!/usr/bin/env python3
"""B09-02 lab: pack the vendor rootfs as a newc cpio initramfs for the full-system QEMU run.

The vendor kernel/DTB are for a TI AM335x board, so the vendor rootfs is booted as an initramfs
with a Debian armmp kernel. Owners and modes come from the ext2 listing (7z l -slt), the file
contents from the debugfs rdump extraction, so the vendor files are byte-identical to the image.

usage: python3 -I build_initramfs.py <workdir> <guest_script_dir> <payload_dir> <kernel_modules_dir>
  <workdir>/rootfs     vendor rootfs (debugfs rdump of the ramdisk component)
  <workdir>/metadata   output of `7z l -slt ramdisk.ext2`
  guest_script_dir/guest-init.sh -> /lab/init ; guest_script_dir/guest-poc.sh -> /lab/poc
  payload_dir/**                 -> /lab/**   (mode file, test images, WTI.unit variants, install.xml)
Writes <workdir>/boot.cpio.gz.
"""
import gzip
import os
import stat
import sys
from pathlib import Path

W, G, P, K = (Path(a) for a in sys.argv[1:5])
R = W / "rootfs"
meta = (W / "metadata").read_text(errors="replace").split("----------\n", 1)[1]
rows = [dict(line.split(" = ", 1) for line in x.splitlines() if " = " in line)
        for x in meta.split("\n\n") if x.startswith("Path = ")]


def mode(s):
    result = dict(zip("d-lpcbs", [stat.S_IFDIR, stat.S_IFREG, stat.S_IFLNK, stat.S_IFIFO, 0, 0, 0]))[s[0]]
    for i, c in enumerate(s[1:]):
        if c in "rwxst":
            result |= (1 << (8 - i))
        if c in "sStT":
            result |= (1 << (11 - i // 3))
    return result


class Cpio:
    ino = 1

    def __init__(self, f):
        self.f = f

    def put(self, name, data=b"", mode=0o100644, uid=0, gid=0, mt=0, major=0, minor=0):
        name = os.fsencode(name) + b"\0"
        hdr = [Cpio.ino, mode, uid, gid, 2 if stat.S_ISDIR(mode) else 1, mt, len(data), 0, 0, major, minor, len(name), 0]
        Cpio.ino += 1
        self.f.write(b"070701" + "".join("%08x" % (n & 0xFFFFFFFF) for n in hdr).encode() + name)
        self.f.write(b"\0" * (-self.f.tell() % 4))
        self.f.write(data)
        self.f.write(b"\0" * (-self.f.tell() % 4))

    def finish(self):
        self.put("TRAILER!!!", mode=0)
        self.f.write(b"\0" * (-self.f.tell() % 512))


n = {"-": 0, "l": 0, "d": 0}
with gzip.open(W / "boot.cpio.gz", "wb", compresslevel=1) as f:
    c = Cpio(f)
    for row in sorted(rows, key=lambda r: (r["Path"].count("/"), r["Path"])):
        name = row["Path"]
        assert not name.startswith("/") and ".." not in Path(name).parts, name
        typ = row["Mode"][0]
        if typ in "bc":
            assert name.startswith("dev/"), name
            continue                      # the guest devtmpfs provides the device nodes
        if typ not in n:
            continue
        n[typ] += 1
        p = R / name
        if typ == "-":
            assert p.is_file() and not p.is_symlink(), name
            data = p.read_bytes()
            assert len(data) == int(row["Size"]), name
        elif typ == "l":
            data = os.fsencode(os.readlink(p))
        else:
            data = b""
        uid, gid = int(row.get("User", 0) or 0), int(row.get("Group", 0) or 0)
        c.put(name, data, mode(row["Mode"]), uid, gid, int(p.lstat().st_mtime))
    c.put("dev/console", mode=0o020600, major=5, minor=1)
    c.put("lab", mode=0o040755)
    for mod in ("virtio_mmio", "failover", "net_failover", "virtio_net", "virtio-rng"):
        c.put("lab/" + mod + ".ko", (K / (mod + ".ko")).read_bytes())
    c.put("lab/init", (G / "guest-init.sh").read_bytes(), 0o100755)
    c.put("lab/poc", (G / "guest-poc.sh").read_bytes(), 0o100755)
    for item in sorted(P.rglob("*")):
        rel = str(item.relative_to(P))
        if item.is_dir():
            c.put("lab/" + rel, mode=0o040755)
        elif item.is_file():
            c.put("lab/" + rel, item.read_bytes())
    c.finish()
print("ext2 entries written:", n, "(static device nodes are replaced by the guest devtmpfs)")
print("initramfs:", W / "boot.cpio.gz", (W / "boot.cpio.gz").stat().st_size, "bytes")
