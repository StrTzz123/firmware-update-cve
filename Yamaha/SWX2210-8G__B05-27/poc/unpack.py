#!/usr/bin/env python3
"""Unpack the Yamaha SWX2210-8G firmware file (Rev.1.02.x, B05-27) with the Python standard library only.

File layout (all offsets are file offsets of swx2210-8g.bin):

  0x0000  QT08 header (0x200 bytes)   }  whole file is XORed with a 512-byte repeating
  0x0200  boot loader, gzip member    }  keystream; the keystream is the ciphertext of the
  0x7a28  gzip member -> application  }  all-zero plaintext block at 0x200 (i.e. itself)
  last 4 zlib CRC32 (little-endian) of the de-obfuscated bytes [0, len-4)

The de-obfuscated image ("dec") is the QT08 container, the gzip member at 0x7a28 inflates to the
monolithic Nucleus PLUS application image (MIPS32 big-endian, runtime VA = 0x80000000 + file offset).

Usage: python3 -I unpack.py <swx2210-8g.bin> <out_dir>
Writes <out_dir>/dec.bin (QT08 container) and <out_dir>/app.bin (inflated application image).
"""
import gzip
import hashlib
import struct
import sys
import zlib
from pathlib import Path


def deobfuscate(data: bytes) -> bytes:
    ks = data[0x200:0x400]                      # plaintext there is all zero -> ciphertext == keystream
    return bytes(b ^ ks[i % 512] for i, b in enumerate(data))


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    raw = src.read_bytes()
    dec = deobfuscate(raw)
    (out / "dec.bin").write_bytes(dec)

    ver = struct.unpack_from(">4H", dec, 0x0C)
    total_le = struct.unpack_from("<I", dec, 0x60)[0]
    stored = dec[-4:]
    calc = zlib.crc32(dec[:-4]) & 0xFFFFFFFF
    print(f"file            {src.name}: {len(raw)} bytes sha256={hashlib.sha256(raw).hexdigest()}")
    print(f"de-obfuscated   {len(dec)} bytes sha256={hashlib.sha256(dec).hexdigest()}  (XOR keystream = bytes 0x200-0x3ff)")
    print(f"0x000 magic     {dec[0:4]!r}")
    print(f"0x00c version   halfwords {ver} -> Rev.{ver[0]}.{ver[1]:02d}.{ver[2]}.{ver[3]:02d}")
    print(f"0x018 build     {dec[0x18:0x30].split(bytes([0]))[0].decode('latin1')!r}")
    print(f"0x034 vendor    {dec[0x34:0x3c]!r}")
    print(f"0x060 length    {total_le:#x} ({total_le})  == len-4: {total_le == len(dec) - 4}   (0x50 = 0x{struct.unpack_from('<I', dec, 0x50)[0]:x})")
    print(f"trailer         stored CRC32 {struct.unpack('<I', stored)[0]:#010x} (LE), zlib.crc32(dec[:-4]) {calc:#010x}, "
          f"match: {struct.unpack('<I', stored)[0] == calc}")
    goff = dec.index(b"\x1f\x8b\x08")
    gz_len = len(dec) - goff - 4
    app = gzip.decompress(dec[goff:len(dec) - 4])
    (out / "app.bin").write_bytes(app)
    print(f"gzip member     @ {goff:#x}, {gz_len} bytes (ends at {len(dec) - 4:#x}) -> app.bin {len(app)} bytes "
          f"sha256={hashlib.sha256(app).hexdigest()}")
    print(f"app magic       {app[0:4]!r}, build {app[0x18:0x30].split(bytes([0]))[0].decode('latin1')!r}, "
          f"version halfwords {struct.unpack_from('>4H', app, 0x0C)}")
    print(f"wrote {out / 'dec.bin'} and {out / 'app.bin'}")


if __name__ == "__main__":
    main()
