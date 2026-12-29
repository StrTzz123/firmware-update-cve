#!/usr/bin/env python3
"""B14-29 / SNR-S4350X-24(48)FC_V707R401C008: stdlib-only unpacker (read-only on the firmware).

    python3 -I unpack_fw.py <firmware.zip> <work_dir>

Layers (offsets verified against the real sample, see README "Verification notes"):
  ZIP      -> SNR-S4350X-24(48)FC_V707R401C008.img  (105561021 B)
  .img     -> 16-byte vendor header "EFE@SQd\\0" + U-Boot FIT (FDT magic 0xd00dfeed @0x10)
  FIT      -> images/kernelos = gzip blob @0xe8, length = BE32 @0xe0 (105481321 B)
  kernel   -> ARM64 Image (119462400 B), built-in initramfs = gzip @0xF4C5F4 (16041460)
  cpio     -> newc archive, 8773 entries -> <work_dir>/rootfs
"""
import gzip
import os
import stat
import struct
import sys
import zipfile
import zlib
from pathlib import Path

fw = Path(sys.argv[1])
work = Path(sys.argv[2])
pkg = work / "pkg"
rootfs = work / "rootfs"
pkg.mkdir(parents=True, exist_ok=True)
rootfs.mkdir(parents=True, exist_ok=True)

# ---- layer 1: delivery ZIP -------------------------------------------------
with zipfile.ZipFile(fw) as z:
    for info in z.infolist():
        print("ZIP  %-48s %10d" % (info.filename, info.file_size))
    img_name = [n for n in z.namelist() if n.endswith(".img")][0]
    small = [n for n in z.namelist() if not n.endswith((".img", ".rom"))]
    for n in small:                                   # README_first.txt, MD5SUMS, changelog
        (pkg / os.path.basename(n)).write_bytes(z.read(n))
    img = pkg / "nos.img"
    with z.open(img_name) as src, open(img, "wb") as dst:
        while True:
            chunk = src.read(1 << 20)
            if not chunk:
                break
            dst.write(chunk)
print("img  extracted ->", img, img.stat().st_size)

# ---- layer 2/3: vendor header + FIT kernelos gzip -------------------------
with open(img, "rb") as f:
    head = f.read(0x100)
assert head[0:8] == b"EFE@SQd\x00", head[0:16]
assert struct.unpack_from(">I", head, 12)[0] == 0x064ABBAD, "vendor magic"
assert head[16:20] == b"\xd0\x0d\xfe\xed", "FIT FDT magic @0x10"
assert head[0xE8:0xEB] == b"\x1f\x8b\x08", "kernelos gzip @0xe8"
klen = struct.unpack_from(">I", head, 0xE0)[0]
print("FIT  @0x10 totalsize=0x%x; kernelos gzip @0xe8 len=%d" % (
    struct.unpack_from(">I", head, 0x14)[0], klen))

image = work / "Image"
with open(img, "rb") as f, open(image, "wb") as dst:
    f.seek(0xE8)
    remaining = klen
    d = zlib.decompressobj(31)
    while remaining:
        chunk = f.read(min(1 << 20, remaining))
        remaining -= len(chunk)
        out = d.decompress(chunk)
        if out:
            dst.write(out)
    out = d.flush()
    if out:
        dst.write(out)
    assert d.eof, "kernel gzip not terminated"
assert image.stat().st_size == 119462400
with open(image, "rb") as f:
    magic = f.read(64)[56:60]
assert magic == b"ARMd", "ARM64 Image magic"
print("kernel Image ->", image, image.stat().st_size, "magic", magic)

# ---- layer 4: built-in initramfs (gzip cpio inside the Image) --------------
with open(image, "rb") as f:
    f.seek(0xF4C5F4)
    assert f.read(3) == b"\x1f\x8b\x08", "initramfs gzip @0xF4C5F4"
    f.seek(0xF4C5F4)
    cpio = work / "initramfs.cpio"
    with open(cpio, "wb") as dst:
        d = zlib.decompressobj(31)
        while not d.eof:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            out = d.decompress(chunk)
            if out:
                dst.write(out)
print("initramfs newc ->", cpio, cpio.stat().st_size)

# ---- layer 5: newc cpio extractor -----------------------------------------
# header: "070701" + 13 x 8 hex (ino mode uid gid nlink mtime filesize devmaj
#         devmin rdevmaj rdevmin namesize check); name and data padded to 4 B
def extract(src, dst_root, listing):
    n_entries = 0
    deferred = {}                      # ino -> [paths waiting for the data holder]
    written = {}                       # ino -> path that carries the data
    with open(src, "rb", buffering=1 << 20) as f, open(listing, "w") as lst:
        while True:
            hdr = f.read(110)
            if len(hdr) < 110 or hdr[:6] != b"070701":
                break
            flds = [int(hdr[6 + 8 * i:14 + 8 * i], 16) for i in range(13)]
            ino, mode, uid, gid, nlink, mtime, size = flds[:7]
            namesize = flds[11]
            name = f.read(namesize)[:-1].decode("utf-8", "replace")
            f.seek((-(110 + namesize)) % 4, 1)
            if name == "TRAILER!!!":
                break
            n_entries += 1
            kind = stat.S_IFMT(mode)
            perm = stat.S_IMODE(mode)
            path = dst_root / name.lstrip("./")
            target = None
            if kind == stat.S_IFLNK:
                target = f.read(size).decode("utf-8", "replace")
            elif kind == stat.S_IFREG:
                if size:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    left = size
                    with open(path, "wb") as dst:
                        while left:
                            chunk = f.read(min(1 << 20, left))
                            if not chunk:
                                raise SystemExit("truncated cpio at " + name)
                            dst.write(chunk)
                            left -= len(chunk)
                    os.chmod(path, perm)
                    if ino in deferred:
                        for other in deferred.pop(ino):
                            os.link(path, other)
                elif nlink > 1:
                    deferred.setdefault(ino, []).append(path)
            f.seek((-size) % 4, 1)
            if kind == stat.S_IFDIR:
                path.mkdir(parents=True, exist_ok=True)
            elif kind == stat.S_IFLNK:
                path.parent.mkdir(parents=True, exist_ok=True)
                if path.is_symlink() or path.exists():
                    path.unlink()
                os.symlink(target, path)
            elif kind == stat.S_IFREG and not size and nlink <= 1:
                path.parent.mkdir(parents=True, exist_ok=True)
                open(path, "wb").close()
                os.chmod(path, perm)
            lst.write("%s %08x %5d:%-5d nlink=%-3d %9d %s%s\n" % (
                stat.filemode(mode), perm, uid, gid, nlink, size, name,
                (" -> " + target) if target else ""))
    return n_entries

n = extract(cpio, rootfs, work / "cpio.lst")
print("rootfs ->", rootfs, "entries:", n)
print("sha256 of Image / cpio:")
os.system("sha256sum %s %s" % (image, cpio))
