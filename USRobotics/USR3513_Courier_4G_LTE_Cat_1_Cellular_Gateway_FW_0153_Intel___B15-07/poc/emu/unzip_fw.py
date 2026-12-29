#!/usr/bin/env python3
"""Extract the vendor firmware zip (read-only on the source) and list its members.

usage: python -I unzip_fw.py <firmware.zip> <dest_dir>
"""
import hashlib
import os
import sys
import zipfile
import zlib

fw, dest = sys.argv[1], sys.argv[2]
with open(fw, "rb") as fh:
    blob = fh.read()
print("zip sha256   :", hashlib.sha256(blob).hexdigest(), "size", len(blob))
print("zip magic    :", blob[:4].hex(), "(0x504b0304 = local file header)")
z = zipfile.ZipFile(fw)
print("comment len  :", len(z.comment))
for i in z.infolist():
    print(f"{i.filename:<46s} size={i.file_size:>10d} csize={i.compress_size:>10d} "
          f"ctype={i.compress_type} crc={i.CRC:08x} ver_extract={i.extract_version} "
          f"date={i.date_time[0]:04d}-{i.date_time[1]:02d}-{i.date_time[2]:02d} "
          f"{i.date_time[3]:02d}:{i.date_time[4]:02d}")
z.extractall(dest)
print("testzip (CRC):", z.testzip())
for i in z.infolist():
    if i.is_dir():
        continue
    p = os.path.join(dest, i.filename)
    data = open(p, "rb").read()
    print("sha256 %s  size_ok=%s crc_ok=%s  %s"
          % (hashlib.sha256(data).hexdigest(), len(data) == i.file_size,
             (zlib.crc32(data) & 0xFFFFFFFF) == i.CRC, i.filename))
