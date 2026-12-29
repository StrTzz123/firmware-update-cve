#!/usr/bin/env python3
"""Unpack GeoVision GV-EBD4700 firmware (B04-10) with read-only access to the sample.

usage: unpack.py <A02-GV-EBD4700_V1.11_2026_10_13.zip> <out_dir>

<out_dir>/package/   outer zip members (uimage.bin, program.bin, u-boot.bin, VERSION, ...)
<out_dir>/vendor.cpio  newc initramfs embedded in the kernel zImage (the initramfs part of /)
<out_dir>/rootfs/    initramfs + UBIFS volume "program" of program.bin merged at /program
The UBIFS modes (rwx bits) are restored from the inodes because a non-root
ubireader run drops them (bin/busybox, update_move, ... must stay executable).
"""
import io
import os
import stat
import sys
import zipfile
import zlib
import struct
from pathlib import Path

fw = Path(sys.argv[1])
out = Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)

# 1. outer zip
with zipfile.ZipFile(fw) as z:
    names = z.namelist()
    z.extractall(out / "package")
print("zip members:", names)

# 2. uImage: 64-byte header + ARM zImage; check the CRC32 the u-Boot boot chain relies on
ui = (out / "package" / "uimage.bin").read_bytes()
magic, hcrc, _time, size, load, ep, dcrc = struct.unpack(">IIIIIII", ui[:28])
assert magic == 0x27051956, "not a legacy uImage"
assert hcrc == zlib.crc32(ui[:4] + b"\x00" * 4 + ui[8:64]), "uImage header CRC mismatch"
assert dcrc == zlib.crc32(ui[64:64 + size]), "uImage data CRC mismatch"
print("uImage: size=%d load=0x%08x data_crc=0x%08x (only a CRC32 protects the kernel)" % (size, load, dcrc))

# 3. the initramfs is a gzip member followed by the newc archive inside the zImage
gz = ui.index(b"\x1f\x8b\x08", 64)
d = zlib.decompressobj(31)
image = d.decompress(ui[gz:])
print("zImage gzip @%d -> %d bytes" % (gz, len(image)))
start = None
cand = 0
while True:
    cand = image.find(b"070701", cand)
    if cand < 0:
        break
    # a plausible header: 13 x 8 hex digits, then a NUL-terminated name
    hdr = image[cand + 6:cand + 110]
    try:
        f = [int(hdr[8 * i:8 * i + 8], 16) for i in range(13)]
    except ValueError:
        cand += 6
        continue
    namesize = f[11]
    if 0 < namesize < 256 and namesize % 4 == 0 and image[cand + 110 + namesize - 1:cand + 110 + namesize] == b"\x00":
        start = cand
        break
    cand += 6
assert start is not None, "initramfs not found"
end = image.index(b"TRAILER!!!\0", start)
end = (end + len(b"TRAILER!!!\0") + 3) & ~3
cpio = image[start:end]
(out / "vendor.cpio").write_bytes(cpio)
print("initramfs cpio: Image[%d:%d] -> %d bytes" % (start, end, len(cpio)))


def newc_extract(data, dest):
    """minimal newc reader: regular files, dirs, symlinks; device nodes are skipped."""
    pos = 0
    n = 0
    skipped = []
    while pos < len(data):
        assert data[pos:pos + 6] in (b"070701", b"070702"), pos
        fields = [int(data[pos + 6 + 8 * i:pos + 14 + 8 * i], 16) for i in range(13)]
        mode, filesize, namesize = fields[1], fields[6], fields[11]
        name = data[pos + 110:pos + 110 + namesize - 1].decode()
        off = (pos + 110 + namesize + 3) & ~3
        body = data[off:off + filesize]
        pos = (off + filesize + 3) & ~3
        if name == "TRAILER!!!":
            break
        p = dest / name
        ftype = mode & 0o170000
        if ftype == 0o040000:
            p.mkdir(parents=True, exist_ok=True)
        elif ftype == 0o120000:
            p.parent.mkdir(parents=True, exist_ok=True)
            if not p.is_symlink() and not p.exists():
                os.symlink(body.split(b"\x00")[0].decode(), p)
        elif ftype == 0o100000:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(body)
            os.chmod(p, (mode & 0o777) or 0o644)
            n += 1
        else:
            skipped.append(name)
    return n, skipped


rootfs = out / "rootfs"
rootfs.mkdir(exist_ok=True)
n, skipped = newc_extract(cpio, rootfs)
print("initramfs: %d regular files, skipped device nodes: %s" % (n, skipped))

# 4. program.bin = UBI -> UBIFS volume "program"
from ubireader.ubifs import output  # noqa: E402
from ubireader.scripts import ubireader_extract_files  # noqa: E402

orig = output._set_file_perms


def set_modes(path, inode):
    """restore rwx bits from the UBIFS inode, never touch host ownership"""
    p = Path(path)
    if p.is_symlink():
        return
    assert str(p.resolve()).startswith(str((out / "ubi").resolve()))
    st = p.lstat()
    if stat.S_ISREG(st.st_mode):
        os.chmod(p, inode["ino"].mode & 0o777)
    elif stat.S_ISDIR(st.st_mode):
        os.chmod(p, inode["ino"].mode & 0o777)


output._set_file_perms = set_modes
sys.argv = ["ubireader_extract_files", "-k", "-o", str(out / "ubi"), str(out / "package" / "program.bin")]
ubireader_extract_files.main()
output._set_file_perms = orig

vols = [d for d in (out / "ubi").iterdir() if d.is_dir()]
assert len(vols) == 1, vols
prog = vols[0] / "program"
assert (prog / "bin" / "update_move").is_file()
# merge at /program (the board mounts ubi0:program there); the initramfs only
# carries an empty placeholder directory tree at /program
for p in sorted((rootfs / "program").rglob("*"), reverse=True):
    assert p.is_dir() and not p.is_symlink(), "unexpected file in initramfs /program: %s" % p
    p.rmdir()
(rootfs / "program").rmdir()
os.rename(prog, rootfs / "program")
vols[0].rmdir()
(out / "ubi").rmdir()
total = sum(1 for p in (rootfs / "program").rglob("*") if p.is_file() and not p.is_symlink())
print("rootfs: /program has %d files; total regular files under rootfs: %d" % (
    total, sum(1 for p in rootfs.rglob("*") if p.is_file() and not p.is_symlink())))
