#!/usr/bin/env python3
"""Build the flash partition table that libota reads from the first 568 bytes of /dev/mtd0.

usage: python -I mkptable.py <out.bin>

`ota_flash_partition_get_table()` fread()s 568 bytes = 20 entries x 28 bytes + 8 trailing
bytes. Entry (little-endian): u32 first erase block, u32 number of erase blocks, u32 size in
bytes @0x08 (range scanned by ota_GetCtrlBlock), u32 size in bytes @0x0c (compared with
ksize/fsize in ota_ProgramApp), u32 MTD device number @0x10 (/dev/mtd%d, third argument of
ota_ProgramImage), char name[8] @0x14 (ota_flash_partition_str_to_idx). The entry index is
the MTD number used for the "ctrl" partition by ota_OpenFlashCtrl(). The first two fields
and the layout of a real phone's table were not available; libota does not read them here.
"""
import struct
import sys

PEB = 0x20000
# name, size in bytes
LAYOUT = [
    ("table", PEB),        # 0: the partition table itself lives at the start of /dev/mtd0
    ("ctrl", 16 * PEB),     # 1: control block (two copies: erase blocks 0 and 1)
    ("k0", 0x400000),      # 2: kernel, bank 0
    ("k1", 0x400000),      # 3: kernel, bank 1
    ("root0", 0x2800000),  # 4: rootfs (UBI), bank 0
    ("root1", 0x2800000),  # 5: rootfs (UBI), bank 1
    ("boot1", 0x40000),    # 6
    ("boot2", 0x40000),    # 7
]
assert 0x24E0000 <= LAYOUT[4][1] and 0x294210 <= LAYOUT[2][1]


def main():
    out = bytearray()
    first = 0
    for idx, (name, size) in enumerate(LAYOUT):
        blocks = size // PEB
        out += struct.pack("<5I8s", first, blocks, size, size, idx, name.encode())
        first += blocks
    out += b"\0" * (568 - len(out))
    assert len(out) == 568
    open(sys.argv[1], "wb").write(out)
    for i in range(20):
        e = out[i * 28:(i + 1) * 28]
        print(i, struct.unpack_from("<5I", e), e[20:28].split(b"\0")[0].decode())


if __name__ == "__main__":
    main()
