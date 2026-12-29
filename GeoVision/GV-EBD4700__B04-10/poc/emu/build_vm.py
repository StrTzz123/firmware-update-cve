#!/usr/bin/env python3
"""Build the lab initramfs for the GeoVision GV-EBD4700 (B04-10) full-system emulation.

usage: build_vm.py --rootfs DIR --vendor-cpio FILE --mods DIR --lab DIR --medium DIR --out FILE

The archive is the untouched vendor initramfs archive followed by extra entries:
  /program/**           vendor UBI volume "program" (mounted at /program on the board)
  /mnt/**               attacker's medium (the board mounts the medium at /mnt, S30ambrwfs:69-72)
  /lab/**               lab files: nandsim.ko (Debian 6.1.0-50-armmp), early, S41lab, webpkg/
  /etc/init.d/S41lab    lab driver, started by the vendor /etc/init.d/rcS (runs S[0-9][0-9]*)
No vendor file is modified.
"""
import argparse
import os
import stat
from pathlib import Path


class Newc:
    def __init__(self, out):
        self.out = out
        self.ino = 0

    def _pad(self, n):
        return b"\x00" * ((-n) % 4)

    def add(self, name, mode, data=b"", nlink=1):
        self.ino += 1
        nb = name.encode() + b"\x00"
        f = [self.ino, mode, 0, 0, nlink, 0, len(data), 0, 0, 0, 0, len(nb), 0]
        hdr = b"070701" + b"".join(b"%08X" % x for x in f) + nb
        self.out.write(hdr + self._pad(len(hdr)) + data + self._pad(len(data)))

    def tree(self, src, prefix):
        n = 0
        src = Path(src)
        dirs = [src] + sorted(p for p in src.rglob("*") if p.is_dir() and not p.is_symlink())
        for d in dirs:
            self.add(str(Path(prefix) / d.relative_to(src)).replace(os.sep, "/"), 0o040755, nlink=2)
        for p in sorted(src.rglob("*")):
            if p.is_symlink():
                self.add(str(Path(prefix) / p.relative_to(src)).replace(os.sep, "/"), 0o120777,
                         os.readlink(p).encode())
            elif p.is_file():
                mode = stat.S_IMODE(p.lstat().st_mode) or 0o644
                self.add(str(Path(prefix) / p.relative_to(src)).replace(os.sep, "/"), 0o100000 | mode,
                         p.read_bytes())
                n += 1
        return n

    def file(self, name, src, mode=0o100755):
        self.add(name, mode, Path(src).read_bytes())

    def finish(self):
        self.add("TRAILER!!!", 0)


def build(rootfs, vendor_cpio, mods, lab, medium, out):
    rootfs, mods, lab, medium = Path(rootfs), Path(mods), Path(lab), Path(medium)
    with open(out, "wb") as f:
        f.write(Path(vendor_cpio).read_bytes())
        c = Newc(f)
        n = c.tree(rootfs / "program", "program")
        n += c.tree(medium, "mnt")
        c.add("lab", 0o040755, nlink=2)          # directories must precede their contents
        c.add("lab/webpkg", 0o040755, nlink=2)
        for z in sorted((medium / "webpkg").glob("*.zip")):
            c.file("lab/webpkg/" + z.name, z)
        for ko in ("nandsim.ko",):
            c.file("lab/" + ko, mods / ko)
        c.file("lab/early", lab / "early")
        c.file("etc/init.d/S41lab", lab / "S41lab")
        c.finish()
    print("initramfs %s: %d bytes (vendor archive %d bytes + %d regular files)"
          % (out, os.path.getsize(out), Path(vendor_cpio).stat().st_size, n))


def main():
    ap = argparse.ArgumentParser()
    for a in ("rootfs", "vendor-cpio", "mods", "lab", "medium", "out"):
        ap.add_argument("--" + a, required=True)
    args = ap.parse_args()
    build(args.rootfs, args.vendor_cpio, args.mods, args.lab, args.medium, args.out)


if __name__ == "__main__":
    main()
