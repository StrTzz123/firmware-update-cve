#!/usr/bin/env python3
"""Parser / forger for the Reolink NVS4 `.paks` update container (B08-13).

Container layout (all little-endian), reverse-spelled 4-byte tags:

  0x00  'SKAP'  u32 head_crc  u32 total_len  u32 board_num(1)  u32 0   (0x14-byte file header)
  0x14  'DIDB'  u32 bdid_crc  board[32] 'NVR_NNT3NA54P'  version[32]
                'v3.6.4.473_26021144'  u32 payload_len  u32 image_count  u32 0
  head_crc = crc32(file[0x08:]), bdid_crc = crc32(file[0x1c:]), img crc = crc32(payload)
  0x68  image records, contiguous (0x58-byte header followed by the payload):
        'SGMI'  u32 crc32  name[32]  version[32]  u32 size  u32 file_offset(0)
                u32 dst_addr(NAND offset)  u32 0

There is no signature, MAC or key material anywhere in the container: the only
per-image integrity value is the CRC32 computed by bc_gen_crc() in the vendor
flasher `/mnt/app/update` (table-driven reflected CRC32 -- see crc32_bc()).

Usage:
  paks_tool.py info    <file.paks>
  paks_tool.py extract <file.paks> <outdir>
  paks_tool.py forge   <file.paks> <out.paks> --patch <name>=<offset>:<hexbytes> [--patch ...]
                        [--keep-img-crc]   (negative control: per-image CRC32 left as is)
"""
import argparse
import os
import struct
import sys
import zlib

FILE_HDR = 0x14
BDID_HDR = 0x54
IMG_HDR = 0x58


def crc32_bc(data):
    """bc_gen_crc(0, data, len) as implemented in the vendor `update` binary.

    update+0x182dc: crc = tbl[(byte ^ crc) & 0xff] ^ (crc >> 8), table at
    update+0x1af00 = standard reflected 0x04C11DB7 table; the caller passes the
    initial value 0 (mov r10,#0 / mov r0,r10 at update+0x1748c..0x1749c) and
    there is no final XOR.  (zlib.crc32() = this value with both ends inverted.)
    """
    return zlib.crc32(data, 0xffffffff) ^ 0xffffffff


def parse(blob):
    assert blob[:4] == b"SKAP", "not a SKAP container"
    _, total_len, = struct.unpack_from("<II", blob, 4)
    assert total_len == len(blob), (total_len, len(blob))
    assert blob[0x14:0x18] == b"DIDB"
    board = blob[0x1C:0x3C].split(b"\0")[0].decode()
    version = blob[0x3C:0x5C].split(b"\0")[0].decode()
    payload_len, count, zero = struct.unpack_from("<III", blob, 0x5C)
    assert payload_len == len(blob) - FILE_HDR - BDID_HDR, hex(payload_len)
    images = []
    pos = FILE_HDR + BDID_HDR
    while pos < len(blob):
        assert blob[pos:pos + 4] == b"SGMI", (hex(pos), blob[pos:pos + 4])
        crc = struct.unpack_from("<I", blob, pos + 4)[0]
        name = blob[pos + 8:pos + 40].split(b"\0")[0].decode()
        ver = blob[pos + 40:pos + 72].split(b"\0")[0].decode()
        size, flash_off, max_size, resv = struct.unpack_from("<IIII", blob, pos + 72)
        data = blob[pos + IMG_HDR:pos + IMG_HDR + size]
        assert len(data) == size
        images.append(dict(off=pos, crc=crc, name=name, ver=ver, size=size,
                           flash_off=flash_off, max_size=max_size, resv=resv, data=data))
        pos += IMG_HDR + size
    assert count == len(images), (count, len(images))
    return dict(board=board, version=version, images=images)


def cmd_info(path):
    blob = open(path, "rb").read()
    c = parse(blob)
    f1, total_len, f3, f4 = struct.unpack_from("<IIII", blob, 4)
    print("file    : %s (%d bytes)" % (path, len(blob)))
    print("header  : SKAP 0x%08x total_len=%d 0x%08x 0x%08x" % (f1, total_len, f3, f4))
    print("bdid    : DIDB 0x%08x board=%s version=%s images=%d" %
          (struct.unpack_from("<I", blob, 0x18)[0], c["board"], c["version"], len(c["images"])))
    print("%-7s %-8s %-9s %-9s %-9s %-10s %-10s %s" %
          ("name", "rec_off", "size", "flash_off", "max_size", "crc_stored", "crc_bc", "match"))
    for im in c["images"]:
        calc = crc32_bc(im["data"])
        print("%-7s 0x%06x %-9d 0x%07x 0x%07x 0x%08x 0x%08x %s" %
              (im["name"], im["off"], im["size"], im["flash_off"], im["max_size"], im["crc"], calc,
               "OK" if calc == im["crc"] else "MISMATCH"))
    last = c["images"][-1]
    print("bytes after last image payload (signature slot?): %d" %
          (len(blob) - last["off"] - IMG_HDR - last["size"]))
    head_crc, = struct.unpack_from("<I", blob, 4)
    bdid_crc, = struct.unpack_from("<I", blob, 0x18)
    print("SKAP head_crc 0x%08x vs crc32(file[0x08:])            0x%08x %s" %
          (head_crc, crc32_bc(blob[8:]), "OK" if head_crc == crc32_bc(blob[8:]) else "MISMATCH"))
    print("DIDB crc      0x%08x vs crc32(file[0x1c:])            0x%08x %s" %
          (bdid_crc, crc32_bc(blob[0x1C:]), "OK" if bdid_crc == crc32_bc(blob[0x1C:]) else "MISMATCH"))


def cmd_extract(path, outdir):
    blob = open(path, "rb").read()
    c = parse(blob)
    os.makedirs(outdir, exist_ok=True)
    for im in c["images"]:
        fn = os.path.join(outdir, im["name"] + ".img")
        with open(fn, "wb") as f:
            f.write(im["data"])
        print("wrote", fn, im["size"])


def cmd_forge(path, out, patches, keep_img_crc=False):
    blob = bytearray(open(path, "rb").read())
    c = parse(bytes(blob))
    by_name = {im["name"]: im for im in c["images"]}
    for spec in patches:
        name, rest = spec.split("=", 1)
        off_hex, hexbytes = rest.split(":", 1)
        im = by_name[name]
        off = im["off"] + IMG_HDR + int(off_hex, 0)
        new = bytes.fromhex(hexbytes)
        old = bytes(blob[off:off + len(new)])
        blob[off:off + len(new)] = new
        calc = crc32_bc(bytes(blob[im["off"] + IMG_HDR:im["off"] + IMG_HDR + im["size"]]))
        if not keep_img_crc:
            struct.pack_into("<I", blob, im["off"] + 4, calc)
        print("patched %s+0x%x: %s -> %s ; restamped crc 0x%08x -> 0x%08x" %
              (name, int(off_hex, 0), old.hex(), new.hex(), im["crc"], calc))
    # container-level CRC32 values checked by paks_parser::parse() before the per-image loop
    # order matters: the board-header CRC32 lies inside the range covered by the container CRC32
    struct.pack_into("<I", blob, 0x18, crc32_bc(bytes(blob[0x1C:])))
    struct.pack_into("<I", blob, 0x04, crc32_bc(bytes(blob[8:])))
    print("restamped SKAP head_crc -> 0x%08x, DIDB crc -> 0x%08x" %
          (struct.unpack_from("<I", blob, 4)[0], struct.unpack_from("<I", blob, 0x18)[0]))
    with open(out, "wb") as f:
        f.write(blob)
    print("wrote", out, len(blob))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("info"); p.add_argument("paks")
    p = sub.add_parser("extract"); p.add_argument("paks"); p.add_argument("outdir")
    p = sub.add_parser("forge"); p.add_argument("paks"); p.add_argument("out")
    p.add_argument("--patch", action="append", default=[])
    p.add_argument("--keep-img-crc", action="store_true",
                   help="negative control: restamp only the container CRC32 values")
    a = ap.parse_args()
    if a.cmd == "info":
        cmd_info(a.paks)
    elif a.cmd == "extract":
        cmd_extract(a.paks, a.outdir)
    else:
        cmd_forge(a.paks, a.out, a.patch, a.keep_img_crc)


if __name__ == "__main__":
    sys.exit(main())
