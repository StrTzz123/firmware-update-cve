#!/usr/bin/env python3
"""B09-01 (WTI Console Server TSM v8.13) - split the U-Boot multi-file uImage.

Standard library only (the server has no binwalk/unsquashfs for the report jobs).
Usage: python3 -I unpack_uimage.py <firmware.img> <out_dir>

Writes <out_dir>/uimage.N (raw components), zImage, ramdisk (gunzipped ext2) and
prints the uImage header, the component table and the bytes that follow the
declared payload (the "MD5 image" trailer that /bin/brmd5 evaluates).
"""
import struct, sys, zlib, hashlib
from pathlib import Path


def main():
    fw, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    b = fw.read_bytes()
    print("file      :", fw, len(b), "bytes")
    print("sha256    :", hashlib.sha256(b).hexdigest())
    # legacy image header: magic, hcrc, time, size, load, ep, dcrc (BE32), os/arch/type/comp (u8), name[32]
    magic, hcrc, ts, size, load, ep, dcrc, os_, arch, typ, comp = struct.unpack_from(">7I4B", b, 0)
    name = b[32:64].split(b"\0", 1)[0].decode("latin1")
    print("magic     : 0x%08x  type=%d comp=%d os=%d arch=%d" % (magic, typ, comp, os_, arch))
    print("image name:", name, " load=0x%08x ep=0x%08x size=%d ts=%d" % (load, ep, size, ts))
    print("hcrc ok   :", zlib.crc32(b[:4] + bytes(4) + b[8:64]) == hcrc)
    print("dcrc ok   :", zlib.crc32(b[64:64 + size]) == dcrc)
    # IH_TYPE_MULTI: a zero-terminated BE32 size table starts right after the 64-byte header
    pos, sizes = 64, []
    while pos < 64 + 4 * 32:
        n, = struct.unpack_from(">I", b, pos)
        pos += 4
        if not n:
            break
        sizes.append(n)
    comp_list = []
    for i, n in enumerate(sizes):
        comp_list.append((pos, n))
        (out / ("uimage.%d" % i)).write_bytes(b[pos:pos + n])
        print("component %d: offset=%d (0x%x) bytes=%d" % (i, pos, pos, n))
        pos = (pos + n + 3) & ~3
    end = 64 + size
    print("payload end: %d (0x%x); file size %d; trailer after payload: %d bytes" % (end, end, len(b), len(b) - end))
    tail = b[end:]
    for off in range(0, len(tail), 16):
        chunk = tail[off:off + 16]
        print("  +%03x: %-48s |%s|" % (off, chunk.hex(" "), "".join(chr(c) if 32 <= c < 127 else "." for c in chunk)))
    for idx, gz in ((0, "zImage"), (1, "ramdisk")):
        raw = b[comp_list[idx][0]:comp_list[idx][0] + comp_list[idx][1]]
        if raw[:2] == b"\x1f\x8b":
            blob = zlib.decompressobj(31).decompress(raw)
            (out / gz).write_bytes(blob)
            print("%-8s: gzip %d -> %d bytes" % (gz, len(raw), len(blob)))


if __name__ == "__main__":
    main()
