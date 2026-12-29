#!/usr/bin/env python3
"""Stdlib-only extraction of the Raritan PX LARA image (read-only on the sample).

usage: extract.py <PX-1.5.13-11595.zip> <out_dir>
"""
import hashlib, io, pathlib, struct, sys, tarfile, zipfile, zlib

src, out = pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
raw = src.read_bytes()
print("zip sha256", hashlib.sha256(raw).hexdigest(), len(raw))
z = zipfile.ZipFile(io.BytesIO(raw))
names = z.namelist()
print("zip entries", names)
name = [n for n in names if n.lower().endswith(".bin")][0]
d = z.read(name)
print("image", name, len(d), "sha256", hashlib.sha256(d).hexdigest())
(out / "image.bin").write_bytes(d)
# LARA header: 16-byte MD5, then "LARA firmware \x03"
print("header md5", d[:16].hex())
print("md5(file[16:])", hashlib.md5(d[16:]).hexdigest(), "match", d[:16] == hashlib.md5(d[16:]).digest())
off = 0x40170
gz = zlib.decompressobj(31)
payload = gz.decompress(d[off:], 100000000)
end = len(d) - len(gz.unused_data)
print("rootfs gzip at", hex(off), "end", hex(end), "tar bytes", len(payload))
(out / "payload.tar").write_bytes(payload)
rootfs = out / "rootfs"
rootfs.mkdir()
with tarfile.open(fileobj=io.BytesIO(payload)) as t:
    t.extractall(rootfs, filter="tar")
with tarfile.open(rootfs / "appfs.tgz") as t:
    t.extractall(rootfs, filter="tar")
print("rootfs entries", sum(1 for _ in rootfs.rglob("*")))
