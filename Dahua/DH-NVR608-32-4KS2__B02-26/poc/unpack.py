#!/usr/bin/env python3
"""Unpack a Dahua "DHI7" firmware container (DH-NVR6XX-4KS2 V3.210.0000.0) with the
Python standard library only.  Read-only on the firmware file.

Layout (all little-endian, offsets in bytes):
  0x000 magic[4] "DHI7" | version[16]
  0x014 dependency[16]      0x024 vendor[16]      0x034 machine[16]     0x044 language[12]
  0x054 item[0] record (0x128 bytes): version[16] "V1.000.0000.0", type[16] "kernel",
        offset u32 @0x74, size u32 @0x78, path[256] @0x7C "/mnt/dom_bin/bzImage"
  0x17C item[1] record (same layout): type[16] "rootfs" @0x18C, offset @0x19C,
        size @0x1A0, path @0x1A4 "/mnt/dom_bin/svr_image.gz"
  0x2A4 CRC32 field: vendor loop over payload [0x3BC, total_size) with initial register 0 and no
       final XOR (so NOT zlib.crc32, see vendor_crc below)      0x2A8 total file size
  0x2AC need_check_script u32                   0x2B0 ext script: offset u32, size u32, path[24]
  0x2D0 48-byte blob  0x300 108-byte blob       0x3BC payload start

The rootfs item is the vendor gzip stream with every byte XORed by 0xFF; after
inverting it is a gzip file holding a 256 MiB ext2 image.

usage: unpack.py <firmware.bin> <outdir>
"""
import gzip
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path


def cstr(b):
    return b.split(b"\0", 1)[0].decode("latin-1")


def parse(fw):
    assert fw[:4] in (b"DHI7", b"PKI7"), fw[:4]
    h = {
        "magic": fw[:4].decode(),
        "version": cstr(fw[0x04:0x14]),
        "dependency": cstr(fw[0x14:0x24]),
        "vendor": cstr(fw[0x24:0x34]),
        "machine": cstr(fw[0x34:0x44]),
        "language": cstr(fw[0x44:0x54]),
    }
    # Item records are 0x128 bytes: version[16], type[16], offset u32, size u32, path[256].
    items = []
    for base in (0x054, 0x17C):
        off, size = struct.unpack_from("<II", fw, base + 0x20)
        path = cstr(fw[base + 0x28:base + 0x28 + 256])
        typ = cstr(fw[base + 0x10:base + 0x20])
        if not typ and not path:
            continue
        items.append({"type": typ, "item_version": cstr(fw[base:base + 0x10]),
                      "offset": off, "size": size, "path": path, "record_off": base})
    h["items"] = items
    h["payload_crc32"] = struct.unpack_from("<I", fw, 0x2A4)[0]
    h["total_size"] = struct.unpack_from("<I", fw, 0x2A8)[0]
    h["need_check_script"] = struct.unpack_from("<I", fw, 0x2AC)[0]
    eoff, esize = struct.unpack_from("<II", fw, 0x2B0)
    h["ext_script"] = {"offset": eoff, "size": esize, "path": cstr(fw[0x2B8:0x2D0])}
    h["blob1_sha256"] = hashlib.sha256(fw[0x2D0:0x300]).hexdigest()
    h["blob2_sha256"] = hashlib.sha256(fw[0x300:0x3BC]).hexdigest()
    return h


def vendor_crc(data):
    """CRC-32 as the vendor updater computes it (table loop, initial register 0, no final XOR):
    zlib.crc32(data) is NOT the same value (it uses the 0xFFFFFFFF init/final XOR convention)."""
    crc, block = 0, bytes(1 << 22)
    n = len(data)
    while n:
        k = min(n, len(block))
        crc = zlib.crc32(block[:k], crc)
        n -= k
    return (zlib.crc32(data) ^ crc) & 0xFFFFFFFF


def main():
    fw_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    fw = fw_path.read_bytes()
    h = parse(fw)
    h["sha256"] = hashlib.sha256(fw).hexdigest()
    payload = fw[0x3BC:h["total_size"]]
    h["payload_crc32_zlib"] = zlib.crc32(payload) & 0xFFFFFFFF          # standard CRC-32, for comparison
    h["payload_crc32_vendor"] = vendor_crc(payload)                     # what the updater compares
    h["payload_crc32_matches"] = h["payload_crc32_vendor"] == h["payload_crc32"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "header.json").write_text(json.dumps(h, indent=2) + "\n")
    print(json.dumps(h, indent=2))
    for it in h["items"]:
        blob = fw[it["offset"]:it["offset"] + it["size"]]
        name = it["path"].rsplit("/", 1)[-1]
        (out / name).write_bytes(blob)
        print(f"{it['offset']:#010x} {it['size']:10d} {it['path']} sha256={hashlib.sha256(blob).hexdigest()}")
    es = h["ext_script"]
    (out / "extended_script.sh").write_bytes(fw[es["offset"]:es["offset"] + es["size"]])
    root = out / "svr_image.gz"
    if root.exists():
        raw = root.read_bytes()
        gz = raw.translate(bytes(range(255, -1, -1)))  # one's complement of every byte
        img = gzip.decompress(gz)
        (out / "rootfs.img").write_bytes(img)
        print(f"rootfs.img: {len(img)} bytes sha256={hashlib.sha256(img).hexdigest()}")


if __name__ == "__main__":
    main()
