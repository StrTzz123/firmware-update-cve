#!/usr/bin/env python3
"""B06-22 step 1: read-only unpack of the vendor zip + CSYS header checks (python stdlib only).

usage: unpack.py <firmware.zip> <lab_dir>
writes <lab_dir>/_work/{Airlive_AC1200R_1.17_upg.bin,fs.sqfs} and prints header facts.
"""
import hashlib, struct, sys, zipfile, zlib
from pathlib import Path

fw = Path(sys.argv[1])
lab = Path(sys.argv[2])
work = lab / "_work"
work.mkdir(parents=True, exist_ok=True)

h = hashlib.sha256(fw.read_bytes()).hexdigest()
print("zip sha256      :", h, "(expected 91f5e5a083c91cb87f182d9d89a5ae015aae278f44fd654578bcd31b56dc3576)")
with zipfile.ZipFile(fw) as z:
    for i in z.infolist():
        print("zip entry       :", i.filename, i.file_size)
    names = [i.filename for i in z.infolist()]
    assert len(names) == 1
    data = z.read(names[0])
binpath = work / names[0]
binpath.write_bytes(data)
print("bin size        :", len(data), "sha256", hashlib.sha256(data).hexdigest())

magic = data[0:4]
product = data[0xC:0x10]
(length,) = struct.unpack("<I", data[0x10:0x14])
print("CSYS magic @0x00:", magic)
print("product  @0x0C  :", product)
print("length   @0x10  : 0x%08X = %d (file size - 20 = %d)" % (length, length, len(data) - 20))

# 16-bit one's-complement style additive checksum as implemented by fmupload.cgi@0x402530:
#   sum = 0; for i in range(0, len, 2): sum = (sum + LE16(data[i:i+2])) & 0xFFFF;  return sum == 0
def csys_checksum(buf, off, ln):
    s = 0
    for i in range(0, ln - 1, 2):
        s = (s + buf[off + i] + (buf[off + i + 1] << 8)) & 0xFFFF
    if ln & 1:
        s = (s + buf[off + ln - 1]) & 0xFFFF
    return s
print("sum16(data[0x14:0x14+len]) & 0xFFFF = 0x%04X  (vendor image must be 0)" % csys_checksum(data, 0x14, length))
print("sum16 incl. 20-byte header         = 0x%04X" % csys_checksum(data, 0, len(data)))

# uImage header at 0x14
uh = data[0x14:0x14 + 64]
(hmagic, hcrc, time, size, load, ep, dcrc, os_, arch, typ, comp) = struct.unpack(">IIIIIIIBBBB", uh[:32])
name = uh[0x20:0x40].rstrip(b"\0")
print("uImage @0x14    : magic 0x%08X hcrc 0x%08X (calc 0x%08X) size %d dcrc 0x%08X name %r" % (
    hmagic, hcrc, zlib.crc32(uh[:0x04] + b"\0" * 4 + uh[0x08:]) & 0xFFFFFFFF, size, dcrc, name))
print("uImage data crc (calc)            : 0x%08X" % (zlib.crc32(data[0x54:0x54 + size]) & 0xFFFFFFFF))
print("0x110000 magic  :", data[0x110000:0x110004], "(hsqs = SquashFS LE)")
SQ = 0x110000
PHYS = 4284416  # 7z physical size of the SquashFS (see unpack.log)
tail = len(data) - SQ - PHYS
print("squashfs span   : 0x110000 .. 0x%X (%d bytes), trailing bytes after it: %d = %s" % (
    SQ + PHYS, PHYS, tail, data[SQ + PHYS:].hex()))
(work / "fs.sqfs").write_bytes(data[SQ:SQ + PHYS])
print("wrote", work / "fs.sqfs")
