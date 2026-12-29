#!/usr/bin/env python3
"""Extract the ELF stored in the zip-wrapped mnt/mtd/ipc/ipc_server of Tenvis 1.2.1.2.pkg.

usage: unzip_inner.py <mnt/mtd/ipc/ipc_server (zip)> <out_elf>
"""
import sys
import zipfile

with zipfile.ZipFile(sys.argv[1]) as z:
    info = z.infolist()
    print([ (i.filename, i.file_size) for i in info ])
    data = z.read(info[0])
open(sys.argv[2], "wb").write(data)
print(f"wrote {sys.argv[2]}: {len(data)} bytes")
