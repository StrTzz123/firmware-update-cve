#!/usr/bin/env python3
"""Unpack the BAS-IP AV-02D firmware (.img = one CramFS v2 image) with 7z and
restore the mode bits / symlinks that p7zip 16.02 drops.

usage:  python3 -I unpack_cramfs.py <firmware.img> <dest_dir>
(read-only on the firmware; everything is written under dest_dir)
"""
import pathlib, platform, stat, struct, subprocess, sys, zlib

fw = pathlib.Path(sys.argv[1]).resolve()
dest = pathlib.Path(sys.argv[2]).resolve()
rootfs = dest / "rootfs"

img = fw.read_bytes()
magic, size = struct.unpack_from("<II", img, 0)
assert magic == 0x28CD3D45 and size == 24891392, "unexpected image header"
crc_stored = struct.unpack_from("<I", img, 32)[0]
scratch = bytearray(img[:size])
scratch[32:36] = b"\0\0\0\0"
crc_calc = zlib.crc32(scratch)
print(f"{fw.name}: CramFS v2 size={size} trailing={len(img) - size} "
      f"crc32(stored)=0x{crc_stored:08x} crc32(computed)=0x{crc_calc:08x}")
assert crc_stored == crc_calc

if not rootfs.is_dir():
    dest.mkdir(parents=True, exist_ok=True)
    subprocess.run(["7z", "x", f"-o{rootfs}", "-y", str(fw)],
                   check=True, stdout=subprocess.DEVNULL)

links = {"bin/user_agent": "/var/etc/user_agent",
         "cfg": "data/cfg",
         "style/qr_gen/qr.json": "qr_en.json"}
count = 0


def walk(offset, p):
    global count
    mode, uid, n, word = struct.unpack_from("<HHII", img, offset)
    n &= 0xFFFFFF
    start = (word >> 6) * 4
    if stat.S_ISDIR(mode):
        pos = start
        while pos < start + n:
            length = (img[pos + 8] & 63) * 4
            name = img[pos + 12:pos + 12 + length].rstrip(b"\0").decode()
            walk(pos, p / name)
            pos += 12 + length
        assert pos == start + n
    elif stat.S_ISLNK(mode):
        rel = str(p.relative_to(rootfs))
        assert rel in links, rel
        if not p.is_symlink():
            p.unlink()
            p.symlink_to(links[rel])
    else:
        assert stat.S_ISREG(mode) and p.is_file() and p.stat().st_size == n
        count += 1
    if not p.is_symlink():
        p.chmod(mode & 0o777)


walk(64, rootfs)
print(f"regular files: {count}; symlinks: {len(links)}; rootfs: {rootfs}")
