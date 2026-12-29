#!/usr/bin/env python3
"""Milesight MSF upgrade container (MSFImage_*) parser / restamper.

Container layout (verified against MSFImage_78.9.0.19-r9, firmware ID B03-25):
  0x000..0x7ff  index area, 0x50-byte records (one per partition)
                u32 offset  @+0x00     u32 size    @+0x04
                u32 hw_id   @+0x08     u32 ver[2]  @+0x0c
                u32 date    @+0x14     char name[8]@+0x18
                u32 crc32   @+0x4c     (zlib polynomial, covers [offset, offset+size))
  0x230         plaintext build record: "YYYY-MM-DD HH:MM:SS" + "version"
  payload       raw partition bytes, no signature block anywhere

The only integrity value in the file is the unkeyed CRC32 per partition, so a
modified image is accepted by the device updater again after `restamp`.

Usage:
  msf_tool.py info    <image>
  msf_tool.py unpack  <image> <outdir>
  msf_tool.py restamp <image> <out>
"""
import hashlib
import pathlib
import struct
import sys
import zlib

HDR = 0x800
STRIDE = 0x50
NREC = 7
NAMES = ["bld", "ker", "fs", "cmd", "jpg", "bld2"]


def records(img):
    out = []
    for i in range(NREC):
        at, n, hw, v1, v2, date = struct.unpack_from("<6I", img, STRIDE * i)
        name = img[STRIDE * i + 0x18:STRIDE * i + 0x20].rstrip(b"\x00").decode("latin1")
        crc = struct.unpack_from("<I", img, STRIDE * i + 0x4c)[0]
        out.append(dict(idx=i, offset=at, size=n, hw_id=hw, ver=(v1, v2), date=date,
                        name=name, crc_stored=crc))
    return out


def build_record(r):
    return struct.pack("<6I", r["offset"], r["size"], r["hw_id"], r["ver"][0], r["ver"][1],
                       r["date"]) + r["name"].encode().ljust(8, b"\x00") + b"\x00" * 0x30


def info(path):
    img = pathlib.Path(path).read_bytes()
    print("image      : %s (%d bytes) sha256=%s" % (path, len(img), hashlib.sha256(img).hexdigest()))
    print("build str  : %r" % img[0x230:0x270].split(b"\x00")[0])
    print("version str: %r" % img[0x250:0x270].split(b"\x00")[0])
    print("%-4s %-10s %-10s %-8s %-22s %-10s %-10s %s" % (
        "idx", "offset", "size", "hw_id", "name", "crc_stored", "crc_calc", "match"))
    for r in records(img):
        if r["offset"] == 0 and r["size"] == 0:
            print("%-4d %-10s %-10s %-8s %-22s" % (r["idx"], "-", "-", "-", repr(r["name"])))
            continue
        calc = zlib.crc32(img[r["offset"]:r["offset"] + r["size"]]) & 0xFFFFFFFF
        print("%-4d 0x%08x 0x%08x 0x%04x   %-22s 0x%08x 0x%08x %s" % (
            r["idx"], r["offset"], r["size"], r["hw_id"], r["name"], r["crc_stored"], calc,
            r["crc_stored"] == calc))


def unpack(path, outdir):
    img = pathlib.Path(path).read_bytes()
    outdir = pathlib.Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    for r in records(img):
        if r["name"] in NAMES:
            (outdir / r["name"]).write_bytes(img[r["offset"]:r["offset"] + r["size"]])
            print("wrote %s/%s (%d bytes)" % (outdir, r["name"], r["size"]))
    fs = next(r for r in records(img) if r["name"] == "fs")
    gz = zlib.decompressobj(31)
    raw = gz.decompress(img[fs["offset"]:fs["offset"] + fs["size"]])
    (outdir / "fs.tar").write_bytes(raw)
    print("wrote %s/fs.tar (%d bytes, gzip eof=%s, trailing=%d)" % (
        outdir, len(raw), gz.eof, len(gz.unused_data)))


def restamp(src, dst):
    img = bytearray(pathlib.Path(src).read_bytes())
    for r in records(img):
        if r["offset"] == 0 and r["size"] == 0:
            continue
        calc = zlib.crc32(img[r["offset"]:r["offset"] + r["size"]]) & 0xFFFFFFFF
        old = r["crc_stored"]
        struct.pack_into("<I", img, STRIDE * r["idx"] + 0x4c, calc)
        print("%-5s offset=0x%08x size=0x%08x crc 0x%08x -> 0x%08x %s" % (
            r["name"], r["offset"], r["size"], old, calc, "(changed)" if old != calc else "(kept)"))
    pathlib.Path(dst).write_bytes(img)
    print("wrote %s (%d bytes) sha256=%s" % (dst, len(img), hashlib.sha256(img).hexdigest()))


def rootfs(src, outdir):
    """extract the fs partition (gzip tar) of image <src> into <outdir>, keeping file modes"""
    import os
    import tarfile
    img = pathlib.Path(src).read_bytes()
    fs = next(r for r in records(img) if r["name"] == "fs")
    gz = zlib.decompressobj(31)
    raw = gz.decompress(img[fs["offset"]:fs["offset"] + fs["size"]])
    outdir = pathlib.Path(outdir)
    n = 0
    with tarfile.open(fileobj=__import__("io").BytesIO(raw)) as tf:
        for m in tf:
            tf.extract(m, outdir, set_attrs=False, filter='tar')
            p = os.path.join(outdir, m.name)
            if (m.isfile() or m.isdir()) and not os.path.islink(p) and os.path.lexists(p):
                os.chmod(p, m.mode & 0o7777)
            n += 1
    print("extracted %d tar members to %s" % (n, outdir))


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "info":
        info(sys.argv[2])
    elif len(sys.argv) >= 4 and sys.argv[1] == "rootfs":
        rootfs(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "unpack":
        unpack(sys.argv[2], sys.argv[3])
    elif len(sys.argv) >= 4 and sys.argv[1] == "restamp":
        restamp(sys.argv[2], sys.argv[3])
    else:
        sys.stderr.write(__doc__)
        sys.exit(2)
