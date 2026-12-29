#!/usr/bin/env python3
"""Unpack the BAS-IP AV-04SD firmware (B16-24) - the .img is ONE CramFS v2 image
(no container, no signature header) - and restore the mode bits / symlinks that
p7zip 16.02 drops.

usage:  python3 -I unpack_cramfs.py <firmware.img> <dest_dir>

The firmware itself is only read. Everything is written under <dest_dir>:
  <dest_dir>/rootfs/   unpacked files (this is the /dnake application partition)
  <dest_dir>/tail.bin  bytes behind the CramFS (trailer)
"""
import pathlib, stat, struct, subprocess, sys, zlib

fw = pathlib.Path(sys.argv[1]).resolve()
dest = pathlib.Path(sys.argv[2]).resolve()
rootfs = dest / "rootfs"

img = fw.read_bytes()
magic, size = struct.unpack_from("<II", img, 0)
assert magic == 0x28CD3D45, "not a CramFS image (little endian)"
crc_stored = struct.unpack_from("<I", img, 32)[0]
scratch = bytearray(img[:size])
scratch[32:36] = b"\0\0\0\0"
crc_calc = zlib.crc32(scratch)
print(f"{fw.name}: {len(img)} bytes; CramFS v2 size={size} trailing={len(img) - size} "
      f"crc32(stored)=0x{crc_stored:08x} crc32(computed)=0x{crc_calc:08x}")
assert crc_stored == crc_calc, "CramFS CRC mismatch"
dest.mkdir(parents=True, exist_ok=True)
(dest / "tail.bin").write_bytes(img[size:])

if not rootfs.is_dir():
    dest.mkdir(parents=True, exist_ok=True)
    listing = subprocess.run(["7z", "l", "-slt", str(fw)], capture_output=True, text=True,
                             env={"PATH": __import__("os").environ["PATH"], "LC_ALL": "C"}).stdout
    subprocess.run(["7z", "x", f"-o{rootfs}", "-y", str(fw)], check=True,
                   stdout=subprocess.DEVNULL)
    # 7z writes CramFS symlinks as plain text files and drops the executable bits
    entries = listing.split("----------\n", 1)[1].strip().split("\n\n")
    modes = {stat.filemode(stat.S_IFREG | i)[1:]: i for i in range(512)}
    n_files = n_links = 0
    for part in entries:
        if not part.startswith("Path = "):
            continue
        e = dict(line.split(" = ", 1) for line in part.splitlines() if " = " in line)
        p = rootfs / e["Path"]
        assert p.resolve().is_relative_to(rootfs.resolve())
        mode = e["Mode"]
        if mode.startswith("l"):
            if p.is_symlink():
                continue
            target = p.read_text()
            p.unlink()
            p.symlink_to(target)
            n_links += 1
            print(f"symlink {e['Path']} -> {target}")
        else:
            p.chmod(modes[mode[1:]])
            n_files += bool(mode[0] == "-")
    print(f"restored: {n_files} regular files, {n_links} symlinks")
print(f"rootfs: {rootfs}")
