#!/usr/bin/env python3
"""Stand-in flash for the qemu-user run of the vendor updater (lab artefact, NOT part of the firmware).

The device keeps its partition table in a U-Boot environment on the "ENV" partition (libota default OtaRegister map:
ENV = /dev/mtd8, 0x20000 bytes).  Neither that partition nor the NAND exist in QEMU, so this script writes
  <dir>/mtdN        : one 0xFF-filled file per partition, later bound onto /dev/mtdN with bwrap
  <dir>/mtd8        : the ENV partition: {u32 crc32 (LE), "mtdparts=...\0", zero padding}
                      crc32 = U-Boot environment CRC-32 (zlib.crc32, init 0) over everything behind the 4-byte CRC
The partition names are the ones libota's default map returns for the image entry ids
(1 kernel, 3 rootfs, 5 customer, 6 nvrservice; all type 1 = A/B banked, ota_ProgramBin appends the target bank
number).  Sizes/offsets are a stand-in chosen large enough for the vendor image.

usage: mkfake.py make <dir>
       mkfake.py count
       mkfake.py verify <dir> <image.z>      compares every image entry with the bytes written to its partition
"""
import hashlib
import struct
import sys
import zlib

ENV_IDX, ENV_SIZE = 8, 0x20000
BANKED = [("kernel", 0x400000), ("rootfs", 0x800000), ("customer", 0x800000), ("nvrservice", 0x400000)]
# (name, size) in partition order; index 8 must be ENV
PARTS = [("UBOOT0", 0x100000), ("LOGO", 0x100000), ("DUMP", 0x100000), ("CTRL", 0x100000), ("MISC", 0x100000),
         ("PM", 0x100000), ("usrdata", 0x100000), ("BOOT1", 0x100000), ("ENV", ENV_SIZE)]
for bank in (0, 1):
    PARTS += [(n + str(bank), s) for n, s in BANKED]
NAMES = {1: "kernel", 3: "rootfs", 5: "customer", 6: "nvrservice"}
TYPE, BIN, DATA = 0x60, 0x6c, 0x174


def make(d):
    import os
    os.makedirs(d, exist_ok=True)
    off, out = 0, []
    for name, size in PARTS:
        out.append("0x%x@0x%x(%s)" % (size, off, name))
        off += size
    spec = ("mtdparts=mtdparts=nand:" + ",".join(out)).encode() + b"\0"   # U-Boot syntax: partitions are comma separated
    env = spec + b"\0" * (ENV_SIZE - 4 - len(spec))
    crc = zlib.crc32(env) & 0xffffffff
    for i, (name, size) in enumerate(PARTS):
        open("%s/mtd%d" % (d, i), "wb").write(struct.pack("<I", crc) + env if i == ENV_IDX else b"\xff" * size)
    print("stand-in flash: %d partitions, 0x%x bytes (%.1f MiB of the 128 MiB NAND); ENV image crc32=0x%08x" % (
        len(PARTS), off, off / 1048576.0, crc))
    print("  " + spec.decode().strip("\0"))


def verify(d, image):
    img = open(image, "rb").read()
    ok, off, written, i = True, DATA, 0, 0
    for i in range(11):
        crc, size, nid = struct.unpack(">III", img[BIN + 12 * i: BIN + 12 * i + 12])
        if not size:
            break
        payload = img[off:off + size]
        hits = []
        for bank in (0, 1):
            idx = [k for k, (n, _) in enumerate(PARTS) if n == NAMES[nid] + str(bank)][0]
            flash = open("%s/mtd%d" % (d, idx), "rb").read()
            if flash[:size] == payload:
                hits.append(bank)
                written += 1
        ok &= bool(hits)
        print("entry%d id=%d (%s, %d bytes, sha256 %s..): found byte-for-byte in partition(s) %s" % (
            i, nid, NAMES[nid], size, hashlib.sha256(payload).hexdigest()[:16],
            ", ".join("%s%d (/dev/mtd%d)" % (NAMES[nid], b, [k for k, (n, _) in enumerate(PARTS) if n == NAMES[nid] + str(b)][0])
                      for b in hits) or "NONE"))
        off += size
    print("RESULT: %d of %d image entries written to flash exactly as supplied" % (written, i))
    return ok


if __name__ == "__main__":
    if sys.argv[1] == "make":
        make(sys.argv[2])
    elif sys.argv[1] == "count":
        print(len(PARTS))
    elif sys.argv[1] == "verify":
        sys.exit(0 if verify(sys.argv[2], sys.argv[3]) else 1)
    else:
        sys.exit(__doc__)
