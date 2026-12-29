#!/usr/bin/env python3
"""B09-02 - split the WTI uImage multi-file container and unpack its ext2 ramdisk.

usage: python3 -I unpack.py <firmware.img> <outdir>

<outdir> receives zImage, ramdisk.ext2, board.dtb and rootfs/ (debugfs rdump, read-only on the
image). Only the Python standard library is used; debugfs (e2fsprogs) does the ext2 extraction.
"""
import gzip
import hashlib
import os
import struct
import subprocess
import sys


def main():
    fw, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    data = open(fw, "rb").read()
    magic, hcrc, time, size, load, ep, dcrc, os_, arch, typ, comp = struct.unpack_from(">7I4B", data, 0)
    name = data[32:64].split(b"\0")[0].decode("latin1")
    print(f"uImage magic=0x{magic:08x} os={os_} arch={arch} type={typ} comp={comp} size={size} name={name!r}")
    assert magic == 0x27051956 and typ == 4, "not a multi-file uImage (IH_TYPE_MULTI=4)"
    # multi-file: big-endian length table, terminated by 0, image data starts at 0x50
    lengths = list(struct.unpack_from(">4I", data, 64))
    assert lengths[3] == 0
    off = 80
    for n, (part, want) in enumerate(zip(("zImage", "ramdisk.ext2", "board.dtb"), lengths)):
        blob = data[off:off + want]
        assert len(blob) == want
        if blob[:2] == b"\x1f\x8b":
            orig = blob[10:blob.index(b"\0", 10)].decode("latin1")
            blob = gzip.decompress(blob)
            print(f"[{n}] {part}: offset={off} stored={want} gzip-name={orig!r} unpacked={len(blob)}")
        else:
            print(f"[{n}] {part}: offset={off} stored={want} (not compressed)")
        open(os.path.join(out, part), "wb").write(blob)
        off += (want + 3) & ~3
    trailer = data[off - (want + 3) % 4 * -1 if False else off - ((want + 3) & ~3) + want:]
    print(f"WTI trailer after last part: {len(trailer)} bytes at 0x{len(data) - len(trailer):x} "
          f"({' | '.join(trailer[i:i + 16].decode('latin1') for i in range(0, 80, 16))} | md5 | {trailer[96:].decode('latin1')})")
    print("md5(file without last 32 bytes) =", hashlib.md5(data[:-32]).hexdigest(),
          "== stored" if hashlib.md5(data[:-32]).digest() == trailer[80:96] else "!= stored")
    rootfs = os.path.join(out, "rootfs")
    os.makedirs(rootfs, exist_ok=True)
    with open(os.path.join(out, "rdump.log"), "wb") as log:
        subprocess.run(["debugfs", "-R", "rdump / " + rootfs, os.path.join(out, "ramdisk.ext2")],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    # rdump keeps on-disk modes: make every directory traversable and every file readable for the user
    for dp, dn, fn in os.walk(rootfs):
        os.chmod(dp, os.stat(dp).st_mode | 0o700)
        for f in fn:
            p = os.path.join(dp, f)
            if not os.path.islink(p) and not os.access(p, os.R_OK):
                os.chmod(p, os.stat(p).st_mode | 0o400)
    print("rootfs extracted to", rootfs)


if __name__ == "__main__":
    main()
