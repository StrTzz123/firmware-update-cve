#!/usr/bin/env python3
"""Decode the i.MX HAB IVT header at offset 0x8000 of a bootloader dump (B12-20, B12-20 image).

Layout (NXP AN12056): tag u8, length u16, version u8, then entry, reserved, dcd, boot_data,
self, csf as little-endian u32. Usage: python3 -I ivt.py <bootloader.bin>
"""
import struct
import sys

d = open(sys.argv[1], "rb").read()
tag, length, version = struct.unpack_from(">BHB", d, 0x8000)
entry, _res, dcd, boot_data, self_addr, csf = struct.unpack_from("<6I", d, 0x8004)  # pointers are LE
base = self_addr - 0x8000          # image offset of the address the IVT is linked at
print(f"IVT tag=0x{tag:02X} len=0x{length:04X} ver=0x{version:02X} entry=0x{entry:08X} "
      f"dcd=0x{dcd:08X} boot_data=0x{boot_data:08X} self=0x{self_addr:08X} csf=0x{csf:08X}")
start, size, plugin, flags = struct.unpack_from("<4I", d, boot_data - base)
print(f"boot_data: start=0x{start:08X} size=0x{size:X} plugin={plugin} flags={flags}")
off = csf - base
print(f"csf pointer -> image offset 0x{off:X}; first 16 bytes there: {d[off:off + 16].hex()}")
print(f"0x400 bytes at the CSF location are all zero: {not any(d[off:off + 0x400])}")
print("HAB SRK table magic d9280243 present in the bootloader area: "
      f"{d.find(bytes.fromhex('d9280243')) >= 0}")
