#!/usr/bin/env python3
"""Unpack Swann NHD-876 full-flash image (B07-10) with the Python standard library.

Layout (all re-derived from the image itself, nothing hard-coded except offsets
that the format defines):

  0x000  "2BL*" header (Fullhan / Ambarella style boot loader header)
  0x100  partition table: 0x40-byte entries = char name[0x18] + u32 x10
         {0, 0, size, flash_offset, load_addr1, load_addr2, flag, crc32, 0, 0}
         The `kernel` partition holds CIMG containers: 64-byte header
         ("CIMG", u32 type, u32 decoded_size, u32 stored_size, u32 field) + payload
         type 0 = raw, type 3 = LZMA (alone), type 4 = LZO (lzop stream)
         rtthread.bin.0 (raw, 0x33000 B) + rtthread.bin.1 (LZO, 0x250000 B) are
         concatenated in memory: flat ARM image at 0xA0000000 .. 0xA0283000
         The `app` partition is a JFFS2 volume (use jefferson to extract).

Usage:  python3 -I unpack_fw.py <Flash_...img> <outdir>
"""
import ctypes as C
import hashlib
import lzma
import re
import struct
import sys
import zlib
from pathlib import Path

BASE = 0xA0000000


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def unlzo(z, log):
    assert z[:9] == b"\x89LZO\0\r\n\x1a\n", "not a lzop stream"
    assert int.from_bytes(z[17:21], "big") == 0x03000001
    pos = 34 + z[33]
    log("  LZOP member %s" % z[34:pos])
    assert zlib.adler32(z[9:pos]) == int.from_bytes(z[pos:pos + 4], "big"), "lzop header adler32"
    pos += 4
    fn = C.CDLL("liblzo2.so.2").lzo1x_decompress_safe
    fn.argtypes = [C.c_char_p, C.c_size_t, C.c_void_p, C.POINTER(C.c_size_t), C.c_void_p]
    out = bytearray()
    while True:
        size = struct.unpack_from(">I", z, pos)[0]
        pos += 4
        if not size:
            break
        csize, adler = struct.unpack_from(">II", z, pos)
        pos += 8
        assert 0 < csize <= size <= 0x40000
        data = z[pos:pos + csize]
        pos += csize
        if csize < size:
            dst = C.create_string_buffer(size)
            length = C.c_size_t(size)
            rc = fn(data, csize, dst, C.byref(length), None)
            assert rc == 0 and length.value == size
            data = dst.raw
        assert zlib.adler32(data) == adler, "block adler32"
        out += data
    assert pos == len(z)
    return bytes(out)


def cimg(fw, off, name, outdir, log):
    assert fw[off:off + 4] == b"CIMG", "no CIMG magic at %#x" % off
    typ, usize, csize, field = struct.unpack_from("<4I", fw, off + 4)
    data = fw[off + 64:off + 64 + csize]
    log("CIMG @%#x: type=%d stored=%#x decoded=%#x field=%#x -> %s" % (off, typ, csize, usize, field, name))
    if typ == 3:
        data = lzma.decompress(data, format=lzma.FORMAT_ALONE)
    elif typ == 4:
        data = unlzo(data, log)
    else:
        assert typ == 0
    assert len(data) == usize
    (outdir / name).write_bytes(data)
    return data, csize


def main():
    fw_path, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    fw = fw_path.read_bytes()
    assert fw[:4] == b"2BL*"
    print("%s  %d bytes  sha256 %s" % (fw_path.name, len(fw), sha256(fw)))
    print("2BL header @0x80: model=%s hw_id=%s version=%s build=%s" % tuple(
        fw[a:b].split(b"\0")[0].decode().strip() for a, b in ((0x80, 0xA0), (0xA0, 0xC0), (0xC0, 0xE0), (0xE0, 0x100))))
    parts = {}
    print("partition table @0x100 (name size flash_offset load_addr)")
    for off in range(0x100, 0xF00, 0x40):
        e = fw[off:off + 0x40]
        name = e[:0x18].split(b"\0")[0]
        if not name or name.startswith(b"\xff"):
            break
        _z, _z, size, foff, load, _l2, flag, crc = struct.unpack_from("<8I", e, 0x18)
        print("  %-12s size=%#-9x flash=%#-9x load=%#x flag=%#x crc32=%#x" % (name.decode(), size, foff, load, flag, crc))
        parts[name.decode()] = (foff, size)
    for name, (foff, size) in parts.items():
        if size:
            (out / ("part_%s.bin" % name)).write_bytes(fw[foff:foff + size])

    # kernel partition: CIMG at its start, the second CIMG right after the first one
    koff = parts["kernel"][0]
    a, ca = cimg(fw, koff, "rtthread.bin.0", out, print)
    b, cb = cimg(fw, koff + 64 + ca, "rtthread.bin.1", out, print)
    image = a + b
    (out / "rtthread.bin").write_bytes(image)
    end = struct.unpack_from("<I", image, 0x4C)[0]
    assert BASE + len(image) == end, "flat image end word at +0x4c"
    print("flat ARM image rtthread.bin: %d bytes @ %#x..%#x sha256 %s" % (len(image), BASE, end, sha256(image)))
    rtt, _ = cimg(fw, parts["rtt-arc"][0], "rtt-arc.bin", out, print)
    print("rtt-arc.bin sha256 %s" % sha256(rtt))
    for s in sorted(set(re.findall(rb"U-Boot 20[0-9][ -~]{10,60}|bootcmd=[ -~]{5,60}", fw))):
        print("  %s" % s.decode())
    ub = fw[parts["uboot"][0]:parts["uboot"][0] + parts["uboot"][1]]
    for s in ("rsa", "sha1", "sha256", "md5", "cert", "sign", "verify"):
        print("  uboot: %-8s %d hit(s)" % (s, len(re.findall(rb"(?i)" + s.encode(), ub))))
    print("JFFS2 app partition: %d bytes (extract with: jefferson %s -d <dir>/rootfs)" % (
        parts["app"][1], out / "part_app.bin"))


if __name__ == "__main__":
    main()
