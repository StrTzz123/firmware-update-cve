#!/usr/bin/env python3
"""Unpack the Zyxel GS1900-10HP release package (B03-08) into a scratch tree.

Layers: ZIP -> *.bix (64-byte header + gzip kernel image + 545-byte "VERS" trailer)
        -> kernel binary -> inner gzip @0x28A000 -> newc CPIO (initramfs)
        -> /sqfs.img and /modsqfs.img: big-endian SquashFS 3.1 whose magic was changed
           from "sqsh" to "qshs" (only the 4 magic bytes differ); on a *copy* the magic is
           restored and the tree is unpacked with unsquashfs (conda env) plus a small
           LD_PRELOAD shim, because the images mix LZMA-alone and zlib blocks.

Nothing is written outside the output directory. Usage:
    python3 -I unpack.py <firmware.zip> <outdir> [<shim.so>]
"""
import hashlib
import os
import stat
import struct
import subprocess
import sys
import zlib
from pathlib import Path


def split_gzip(buf, off):
    d = zlib.decompressobj(31)
    out = d.decompress(buf[off:]) + d.flush()
    assert d.eof, "gzip stream not complete"
    return out, d.unused_data


def main():
    fw, out = Path(sys.argv[1]), Path(sys.argv[2])
    shim = Path(sys.argv[3]) if len(sys.argv) > 3 else None
    out.mkdir(parents=True, exist_ok=True)
    print("firmware sha256", hashlib.sha256(fw.read_bytes()).hexdigest())
    names = subprocess.run(["unzip", "-Z1", str(fw)], capture_output=True, text=True, check=True).stdout.split()
    print("zip members:", names)
    tmp = out / "_unzip_tmp"
    subprocess.run(["unzip", "-q", "-o", str(fw), "-d", str(tmp)], check=True)
    bix = list(tmp.rglob("*.bix"))
    assert len(bix) == 1, bix
    data = bix[0].read_bytes()
    bix_rel = bix[0].relative_to(tmp)
    print("bix:", bix_rel, len(data), "bytes, sha256", hashlib.sha256(data).hexdigest())

    # --- 64-byte header ---
    h = struct.unpack(">16I", data[:64])
    print("bix header words:", " ".join("%08x" % w for w in h))
    for i, w in enumerate(h):
        if w:
            print("  word[%2d] @0x%02x = 0x%08x (%d)" % (i, 4 * i, w, w))
    kernel, trailer = split_gzip(data, 64)
    bix_end = len(data) - len(trailer)
    print("kernel image: %d bytes (bix 0x40..0x%x), sha256 %s" % (len(kernel), bix_end, hashlib.sha256(kernel).hexdigest()))
    print("trailer: %d bytes at bix offset 0x%x" % (len(trailer), bix_end))
    print("trailer text:\n" + trailer.decode("latin1"))
    # Candidate integrity values (which ones the firmware really compares is established
    # from libfw.so in the report, see imageforge.py): plain zlib CRC-32.
    hz = data[:4] + b"\0" * 4 + data[8:64]          # header with word[1] zeroed
    print("  zlib.crc32(header with word[1]=0)          = 0x%08x" % (zlib.crc32(hz) & 0xFFFFFFFF))
    for label, lo, hi in (("gzip stream", 64, bix_end), ("word[0xC] bytes from 0x40", 64, 64 + h[0xC])):
        c = zlib.crc32(data[lo:hi]) & 0xFFFFFFFF
        print("  zlib.crc32(%s) len=%d = 0x%08x" % (label, hi - lo, c))

    (out / "vmlinux_org.bin").write_bytes(kernel)
    (out / "trailer.bin").write_bytes(trailer)
    inner, rest = split_gzip(kernel, 0x28A000)
    print("initramfs cpio: %d bytes, %d bytes follow" % (len(inner), len(rest)))
    (out / "inner.img").write_bytes(inner)

    rootfs = out / "rootfs"
    rootfs.mkdir()
    i = n_special = 0
    while i + 110 <= len(inner):
        assert inner[i:i + 6] == b"070701", i
        f = [int(inner[j:j + 8], 16) for j in range(i + 6, i + 110, 8)]
        mode, size, namesize = f[1], f[6], f[11]
        name = inner[i + 110:i + 110 + namesize - 1].decode().lstrip("/")
        a = (i + 110 + namesize + 3) & ~3
        body = inner[a:a + size]
        i = (a + size + 3) & ~3
        if name == "TRAILER!!!":
            break
        p = rootfs / name
        assert ".." not in p.parts and not p.is_symlink()
        if stat.S_ISDIR(mode):
            p.mkdir(exist_ok=True)
        elif stat.S_ISREG(mode):
            p.write_bytes(body)
            p.chmod(0o755 if mode & 0o111 else 0o644)
        elif stat.S_ISLNK(mode):
            p.symlink_to(body.rstrip(b"\0").decode())
        else:
            n_special += 1
    print("initramfs extracted to rootfs/ (%d special files skipped)" % n_special)

    for name in ("sqfs", "modsqfs"):
        img = rootfs / (name + ".img")
        raw = img.read_bytes()
        print("%s.img: %d bytes, magic %r, sha256 %s" % (name, len(raw), raw[:4], hashlib.sha256(raw).hexdigest()))
        fixed = out / (name + ".sqsh")
        fixed.write_bytes(b"sqsh" + raw[4:])
        env = dict(os.environ)
        if shim:
            env["LD_PRELOAD"] = str(shim)
        cmd = ["unsquashfs", "-no-xattrs", "-processors", "2", "-no-progress", "-d", str(rootfs / name), str(fixed)]
        r = subprocess.run(cmd, capture_output=True, text=True, env=env)
        print("unsquashfs %s -> rc=%d, %d files" % (name, r.returncode, sum(1 for _ in (rootfs / name).rglob("*"))))
        if r.returncode:
            print(r.stdout[-2000:], r.stderr[-2000:])
    files = sum(1 for p in rootfs.rglob("*") if p.is_file() and not p.is_symlink())
    print("done: %d regular files under %s" % (files, rootfs))


if __name__ == "__main__":
    main()
