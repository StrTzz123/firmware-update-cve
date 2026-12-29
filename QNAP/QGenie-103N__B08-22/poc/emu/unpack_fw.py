#!/usr/bin/env python3
"""Unpack QGenie_Recovery.zip with the Python standard library only (read-only on the firmware file).

usage: unpack_fw.py <QGenie_Recovery.zip> <out_dir>
  <out_dir>/zip/QGenie_Recovery.bix   uImage (legacy header, LZMA kernel at 0x40, SquashFS at 0x1d0000)
  <out_dir>/rootfs.squashfs            the SquashFS image carved with the size from its superblock
"""
import hashlib, struct, sys, zipfile

fw, out = sys.argv[1], sys.argv[2]
z = zipfile.ZipFile(fw)
bix = z.read("QGenie_Recovery.bix")
magic, hcrc, size = struct.unpack_from(">III", bix, 0)
print("## %s: %s" % (fw.rsplit("/", 1)[-1], ", ".join("%s %d bytes" % (i.filename, i.file_size) for i in z.infolist())))
print("## QGenie_Recovery.bix: %d bytes, sha256 %s" % (len(bix), hashlib.sha256(bix).hexdigest()))
print("## uImage magic 0x%08x, size %d, name %r" % (magic, size, bix[32:64].rstrip(b"\0")))
assert magic == 0x27051956
off = bix.find(b"hsqs")
used = struct.unpack_from("<Q", bix, off + 40)[0]
print("## SquashFS at 0x%x, bytes_used %d (0x%x)" % (off, used, used))
open(out + "/zip/QGenie_Recovery.bix", "wb").write(bix)
open(out + "/rootfs.squashfs", "wb").write(bix[off:off + used])
