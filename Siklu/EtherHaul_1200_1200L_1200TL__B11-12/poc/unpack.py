#!/usr/bin/env python3
"""Unpack EH-1200_1200L_1200TL.ZIP (B11-12) into a scratch directory using only the standard library
plus the conda unsquashfs (squashfs 3.1, big-endian).

usage: unpack.py <EH-1200_1200L_1200TL.ZIP> <scratch_dir>
Layout inside the uImage: 0x000000 uImage header (64 B) + stage-1 loader, 0x020000 squashfs rootfs
(12,388,350 B), 0xBF1000 LZMA kernel.  Nothing is written outside <scratch_dir>."""
import hashlib
import os
import struct
import subprocess
import sys
import zipfile
import zlib

zip_path, out = sys.argv[1], sys.argv[2]
assert hashlib.sha256(open(zip_path, "rb").read()).hexdigest() == \
    "90ef1e7b4dda166cc78da79de9e8afb137ea1b54f26eb7d359ab2620289d5f25", "unexpected firmware file"
os.makedirs(os.path.join(out, "zip"), exist_ok=True)
zipfile.ZipFile(zip_path).extractall(os.path.join(out, "zip"))
uimg = [os.path.join(r, n) for r, _, fs in os.walk(os.path.join(out, "zip")) for n in fs if n.startswith("siklu-uimage-")]
assert len(uimg) == 1, uimg
d = open(uimg[0], "rb").read()
magic, hcrc, time_, size, load, ep, dcrc = struct.unpack(">IIIIIII", d[:28])
assert magic == 0x27051956 and len(d) == size + 64
hdr = d[:4] + b"\0\0\0\0" + d[8:64]
print("uImage: name=%r size=%d hcrc=%08x (ok=%s) dcrc=%08x (ok=%s)" % (
    d[32:64].split(b"\0")[0].decode(), size, hcrc, zlib.crc32(hdr) & 0xFFFFFFFF == hcrc, dcrc,
    zlib.crc32(d[64:]) & 0xFFFFFFFF == dcrc))
sq = os.path.join(out, "squashfs.bin")
open(sq, "wb").write(d[0x20000:0x20000 + 12388350])
# (a non-root extraction cannot create the device nodes under dev/, so unsquashfs exits with status 2
#  although the extraction succeeds -> verify by file)
subprocess.run(["unsquashfs", "-q", "-n", "-d", os.path.join(out, "rootfs"), sq], stdout=subprocess.DEVNULL)
assert os.path.getsize(os.path.join(out, "rootfs", "home/sw/bin/cli.bin")) == 36912, "extraction failed"
print("rootfs:", os.path.join(out, "rootfs"), "| file modes as stored in the image: unsquashfs -ll", sq)
