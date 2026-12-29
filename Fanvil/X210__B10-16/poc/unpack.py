#!/usr/bin/env python3
"""Unpack the Fanvil X210 `.z` upgrade image (B10-16) without root.

usage: python -I unpack.py <vendor.z> <work_dir>

Layout (offsets are byte offsets in the file):
  0x000  0x40  packet header (magic 16 B, digest 16 B, ..., PID "6924" at 0x3C)
  0x040  0x20  BINN header
  0x060  0x0C  OTA TypeHdr  {u32 magic 0x7d9f8001, u32 version, u32 crc32}   (big-endian)
  0x06C  0x94  OTA AppHdr   {kcrc, ksize, fcrc, fsize, ..., date, name, crc} (big-endian)
  0x100  ksize bytes  kernel zImage
  0x100+ksize  fsize bytes  UBI image (UBIFS volume "rootfs")

The UBIFS volume is extracted with the server's `ubi-reader`. It is run in a mode that
restores the execute bits and records device nodes instead of creating them on the host
(no mknod / chown as an unprivileged user). Prints the recomputed CRC fields.
"""
import hashlib
import json
import os
import stat
import struct
import sys
import zlib
from pathlib import Path

MAGIC = b"+<_>)<(>*<&>^<%>"


def crc32_noinv(data: bytes) -> int:
    """Broadcom bcm_crc32_noinv(seed=0xFFFFFFFF): zlib.crc32 without the final XOR."""
    return zlib.crc32(data) ^ 0xFFFFFFFF


def parse(b: bytes) -> dict:
    assert b[:16] == MAGIC, "bad packet magic"
    magic, ver, tcrc = struct.unpack_from(">III", b, 0x60)
    kcrc, ksize, fcrc, fsize = struct.unpack_from(">IIII", b, 0x6C)
    date = b[0x6C + 0x14:0x6C + 0x84].split(b"\0")[0]
    name = b[0x6C + 0x84:0x6C + 0x104].split(b"\0")[0]
    acrc = struct.unpack_from(">I", b, 0x6C + 0x90)[0]
    return {
        "pid": b[0x3C:0x40].decode("latin1"),
        "digest_hex": b[0x10:0x20].hex(),
        "type_magic": hex(magic), "type_version": ver, "type_crc": hex(tcrc),
        "type_crc_calc": hex(crc32_noinv(b[0x60:0x68])),
        "kcrc": hex(kcrc), "ksize": hex(ksize), "fcrc": hex(fcrc), "fsize": hex(fsize),
        "app_crc": hex(acrc), "app_crc_calc": hex(crc32_noinv(b[0x6C:0x6C + 0x90])),
        "date": date.decode("latin1"), "name": name.decode("latin1"),
        "kernel_crc_calc": hex(crc32_noinv(b[0x100:0x100 + ksize])),
        "rootfs_crc_calc": hex(crc32_noinv(b[0x100 + ksize:0x100 + ksize + fsize])),
    }


def main() -> None:
    fw = Path(sys.argv[1]).resolve()
    work = Path(sys.argv[2]).resolve()
    work.mkdir(parents=True, exist_ok=True)
    b = fw.read_bytes()
    info = parse(b)
    for k, v in info.items():
        print(f"{k:16s} {v}")
    assert b[0x294310:0x294314] == b"UBI#"
    assert 0x100 + int(info["ksize"], 16) == 0x294310
    (work / "zImage").write_bytes(b[0x100:0x294310])
    ubi = work / "root.ubi"
    ubi.write_bytes(b[0x294310:0x294310 + int(info["fsize"], 16)])

    from ubireader.ubifs import output
    from ubireader.scripts import ubireader_extract_files as cli

    vol = work / "vol"
    root = (vol / "4294967295/rootfs").resolve()
    devices = {}

    def setperms(path, inode):
        path = Path(path)
        if path.is_symlink():
            return
        assert path.resolve().is_relative_to(root)
        if path.is_dir():
            os.chmod(path, inode["ino"].mode & 0o777 | 0o700)
        else:
            os.chmod(path, inode["ino"].mode & 0o777 | 0o600)

    def record(path, mode, dev):
        name = Path(path).resolve().relative_to(root)
        devices[str(name)] = [oct(mode), os.major(dev), os.minor(dev)]
        Path(path).touch(exist_ok=False)

    output._set_file_perms = setperms
    os.mknod = record
    sys.argv = ["ubireader_extract_files", "-k", "-o", str(vol), str(ubi)]
    cli.main()
    for path in devices:
        (root / path).unlink()
    (work / "devices.json").write_text(json.dumps(devices, indent=2) + "\n")
    n = sum(1 for p in root.rglob("*"))
    print("rootfs", root, "entries", n)
    print("device nodes recorded (not created on host):", devices)


if __name__ == "__main__":
    main()
