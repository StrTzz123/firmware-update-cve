#!/usr/bin/env python3
"""Read-only unpack of cnMatrix-EXTX-5.0.3-r4.tar.gz (B11-07) with the Python stdlib only.

tar.gz -> manifest.mf + image.sign + <name>.img (uImage) -> zImage -> gzip@0x6898 -> vmlinux
-> gzip@7668004 -> cpio newc initramfs -> <out>/rootfs

usage: python3 -I unpack_fw.py <firmware.tar.gz> <out_dir>
"""
import gzip
import hashlib
import io
import os
import stat
import struct
import sys
import tarfile
import zlib


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_newc(data, out_root):
    """Extract a cpio 'newc' archive (bytes) into out_root. Returns (n_files, skipped_specials)."""
    off = 0
    n = 0
    skipped = []
    while off + 110 <= len(data):
        magic = data[off:off + 6]
        if magic not in (b"070701", b"070702"):
            raise ValueError("bad cpio magic %r at 0x%x" % (magic, off))
        f = [int(data[off + 6 + 8 * i:off + 14 + 8 * i], 16) for i in range(13)]
        (ino, mode, uid, gid, nlink, mtime, filesize, devmaj, devmin, rmaj, rmin, namesize, check) = f
        name_off = off + 110
        name = data[name_off:name_off + namesize - 1].decode("utf-8", "replace")
        data_off = (name_off + namesize + 3) & ~3
        filedata = data[data_off:data_off + filesize]
        off = (data_off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        n += 1
        rel = name.lstrip("./")
        if not rel or name.startswith("/") or ".." in name.split("/"):
            skipped.append((name, "unsafe path"))
            continue
        dst = os.path.join(out_root, rel)
        ftype = mode & 0o170000
        try:
            if ftype == stat.S_IFDIR:
                os.makedirs(dst, exist_ok=True)
            elif ftype == stat.S_IFREG:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.islink(dst):
                    os.unlink(dst)
                with open(dst, "wb") as out:
                    out.write(filedata)
                os.chmod(dst, mode & 0o7777)
            elif ftype == stat.S_IFLNK:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                target = filedata.rstrip(b"\0").decode("utf-8", "replace")
                if os.path.lexists(dst):
                    os.unlink(dst)
                os.symlink(target, dst)
            else:
                skipped.append((name, oct(mode)))
        except Exception as e:  # keep going, report
            skipped.append((name, "error %s" % e))
    return n, skipped, off


def main():
    fw, out = sys.argv[1], sys.argv[2]
    pkg = os.path.join(out, "pkg")
    os.makedirs(pkg, exist_ok=True)
    print("firmware :", fw)
    print("size     :", os.path.getsize(fw))
    print("sha256   :", sha256_file(fw))

    with tarfile.open(fw, "r:gz") as tf:
        for m in tf.getmembers():
            mtype = m.type if isinstance(m.type, int) else ord(m.type)
            print("tar member: %-36s %10d bytes type=%d mode=%o" % (m.name, m.size, mtype, m.mode))
            tf.extract(m, pkg)
    for root, _, files in os.walk(pkg):
        for fn in files:
            p = os.path.join(root, fn)
            print("   %s  %10d  %s" % (hashlib.sha256(open(p, "rb").read()).hexdigest()[:16], os.path.getsize(p), p))

    for fn in os.listdir(pkg):
        if fn.endswith(".img"):
            img_path = os.path.join(pkg, fn)
    img = open(img_path, "rb").read()
    (magic, hcrc, time, size, load, ep, dcrc) = struct.unpack(">7I", img[:28])
    os_, arch, typ, comp = img[28], img[29], img[30], img[31]
    name = img[32:64].rstrip(b"\0").decode()
    print("\nuImage   : magic=0x%08x name=%r os=%d arch=%d type=%d comp=%d size=%d load=0x%x ep=0x%x"
          % (magic, name, os_, arch, typ, comp, size, load, ep))

    # zImage payload: locate the gzip'd kernel
    gz_off = img.find(b"\x1f\x8b\x08", 64)
    print("gzip@0x%x in .img" % gz_off)
    kern = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(img[gz_off:])
    kern_path = os.path.join(out, "kern.out")
    open(kern_path, "wb").write(kern)
    print("vmlinux  : %d bytes -> %s" % (len(kern), kern_path))

    # embedded initramfs (gzip) inside vmlinux
    cpio_off = 7668004
    assert kern[cpio_off:cpio_off + 3] == b"\x1f\x8b\x08", "no gzip at %d" % cpio_off
    cpio = zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(kern[cpio_off:])
    cpio_path = os.path.join(out, "rootfs.cpio")
    open(cpio_path, "wb").write(cpio)
    print("cpio     : %d bytes (newc magic %r) -> %s" % (len(cpio), cpio[:6], cpio_path))

    rootfs = os.path.join(out, "rootfs")
    n, skipped, _ = parse_newc(cpio, rootfs)
    print("rootfs   : %d cpio entries -> %s ; skipped specials: %d" % (n, rootfs, len(skipped)))
    for s in skipped[:12]:
        print("   skipped:", s)


if __name__ == "__main__":
    main()
