#!/usr/bin/env python3
"""Unpack the LevelOne WAC-2000 firmware with the Python standard library only.

ZIP -> *.ubin -> 48-byte "QQ/MT7621" header -> uImage (0x30) -> LZMA kernel (0x70)
    -> embedded LZMA-compressed newc CPIO initramfs at 0x4e6ec8 of the kernel image.

Usage: unpack.py <firmware.zip> <out_dir>   (writes *.ubin, READ_ME.txt, vendor.cpio)
"""
import hashlib, lzma, pathlib, sys

src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
data = src.read_bytes()
print("zip sha256   ", hashlib.sha256(data).hexdigest())
z = __import__("zipfile").ZipFile(src)
for i in z.infolist():
    d = z.read(i)
    print("zip entry    ", i.filename, i.file_size, "sha256", hashlib.sha256(d).hexdigest())
    (out / pathlib.Path(i.filename).name).write_bytes(d)
ub = next(out.glob("*.ubin")).read_bytes()
print("header 0x00  ", ub[:0x30].hex())
print("magic/model  ", ub[:2], ub[4:12], "payload len(BE)", int.from_bytes(ub[0x0C:0x10], "big"),
      "partition", ub[0x20:0x21])
print("header md5   ", ub[0x10:0x20].hex(), "== md5(payload)", hashlib.md5(ub[0x30:]).hexdigest() == ub[0x10:0x20].hex())
img = lzma.decompress(ub[0x70:], format=lzma.FORMAT_ALONE)
print("kernel image ", len(img), "bytes")
d = lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
cpio = d.decompress(img[0x4E6EC8:], max_length=1 << 27)
print("initramfs    ", len(cpio), "bytes, newc magic", cpio[:6], "eof", d.eof)
assert d.eof and cpio.startswith(b"070701")
(out / "vendor.cpio").write_bytes(cpio)
print("wrote", out / "vendor.cpio")
