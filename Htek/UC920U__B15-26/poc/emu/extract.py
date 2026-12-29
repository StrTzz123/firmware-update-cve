#!/usr/bin/env python3
"""B15-26 (Htek UC920U fw920U 2.42.6.7.123) - unpack helper, stdlib only.

  python3 -I extract.py <fw.zip> <work_dir>

<fw.zip>            vendor archive (read-only)
<work_dir>          scratch directory; receives
                      fw/920U/fw920U.rom   container as shipped
                      root.ubifs           UBIFS payload of rootfs_dspg.bin (0x200 sub-header removed)
                      rom_header.bin       first 0x400 bytes of the .rom
and prints the efile_list index plus the header fields used by the device.
"""
import hashlib
import struct
import sys
import zipfile
from pathlib import Path

EXPECT_SHA256 = "e873077c388819d6bb97fbca1cf235e530fc3ac8455ccc8488074fb497cf49f5"


def expected_len(w):
    """Formula recovered from UpgradeImpl_CheckRomFile (voip+0x18de64)."""
    ror = lambda v, n: ((v >> n) | (v << (32 - n))) & 0xFFFFFFFF
    return ((((w ^ ror(w, 16)) >> 8) & ~0xFF00) ^ ror(w, 8)) << 1 & 0xFFFFFFFF


def main():
    zpath, work = Path(sys.argv[1]), Path(sys.argv[2])
    data = zpath.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    print(f"zip        : {zpath.name}  size={len(data)}  sha256={digest}")
    assert digest == EXPECT_SHA256, "sample hash mismatch"
    (work / "fw").mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zpath) as z:
        for info in z.infolist():
            print(f"zip member : {info.filename}  size={info.file_size}")
        z.extractall(work / "fw")
    rom_path = next((work / "fw").rglob("fw920U.rom"))
    rom = rom_path.read_bytes()
    print(f"rom        : {rom_path.name}  size={len(rom)}  sha256={hashlib.sha256(rom).hexdigest()}")
    (work / "rom_header.bin").write_bytes(rom[:0x400])

    w0, w1 = struct.unpack_from("<II", rom, 0)
    print(f"head[0:4]  = 0x{w0:08x} (LE word the device loads with fread)   head[4:8] = 0x{w1:08x}")
    print(f"expected_len(head[0:4]) = {expected_len(w0)}   real length = {len(rom)}")
    print(f"0x10 name  : {rom[0x10:0x28].rstrip(bytes([0])).decode(errors='replace')!r}")
    print(f"0x28 tag   : {rom[0x28:0x40].rstrip(bytes([0])).decode(errors='replace')!r}")
    print(f"0x3e0 ver  : {rom[0x3E0:0x3F0].rstrip(bytes([0])).decode(errors='replace')!r}")
    print(f"0x3f0 16B  : {rom[0x3F0:0x400].hex()}")

    print("\nefile_list (index at 0x20, 30-byte entries: >u32 off/2, >u32 len/2, 22-byte name)")
    out = work / "parts"
    out.mkdir(exist_ok=True)
    for i in range(0x20, 0x200 - 29, 30):
        off, n, name = struct.unpack_from(">II22s", rom, i)
        name = name.rstrip(b"\0").decode()
        if not name:
            break
        off, n = off * 2, n * 2
        assert off + n <= len(rom)
        print(f"  {name:18} offset={off:9} length={n:9} entry@0x{i:x}")
        (out / name).write_bytes(rom[off:off + n])
        if name == "rootfs_dspg.bin":
            ubi = rom[off + 0x200:off + n]
            (work / "root.ubifs").write_bytes(ubi)
            print(f"  rootfs_dspg.bin: 0x200 sub-header, UBIFS starts at rom 0x{off + 0x200:x} "
                  f"magic={ubi[:4].hex()} len={len(ubi)} ({len(ubi) / 126976:.0f} x 126976)")


if __name__ == "__main__":
    main()
