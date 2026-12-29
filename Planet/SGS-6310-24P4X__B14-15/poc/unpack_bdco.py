#!/usr/bin/env python3
"""Unpack a Planet/BDCOM "BDCO" firmware package (.zip -> .bin -> flash image).

Layout of the .bin (all multi-byte fields big-endian):
  0x00  "BDCO" | 0x04 version(=3) | 0x08 load addr | 0x0c entry | 0x10 packed size
  0x14  payload offset (0x2040)    | 0x18 version string | 0x1c build date
  0x30  N x uint32 compressed sizes of consecutive RAR v3 archives
  0x2040..0x2040+packed  RAR chunks, each holding one 512 KiB ".temp" piece
  tail   TLV metadata (key 0xA "aux ver info", 0xD default config, ...) + ASCII SHA-256

Usage: unpack_bdco.py <fw.zip> <work_dir>
Writes <work_dir>/unzip/<name>.bin, <work_dir>/rar/NN.rar, <work_dir>/payload/firmware.bin,
       <work_dir>/payload/tail.bin
"""
import hashlib
import struct
import subprocess
import sys
import zipfile
import zlib
from pathlib import Path


def main():
    zpath, work = Path(sys.argv[1]), Path(sys.argv[2])
    (work / "unzip").mkdir(parents=True, exist_ok=True)
    (work / "rar").mkdir(exist_ok=True)
    (work / "payload").mkdir(exist_ok=True)
    raw = zpath.read_bytes()
    print(f"{zpath.name}: {len(raw)} bytes sha256={hashlib.sha256(raw).hexdigest()}")
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        assert len(names) == 1, names
        data = z.read(names[0])
    (work / "unzip" / names[0]).write_bytes(data)
    print(f"{names[0]}: {len(data)} bytes sha256={hashlib.sha256(data).hexdigest()}")
    assert data[:4] == b"BDCO", "bad magic"
    ver, load, entry, packed, start = struct.unpack_from(">5I", data, 4)
    vmajor, vminor, vpatch, vtag = data[0x18:0x1C]
    year, month = struct.unpack_from(">HH", data, 0x1C)
    print(f"BDCO ver={ver} load={load:#x} entry={entry:#x} packed={packed:#x} payload_off={start:#x}")
    print(f"version={vmajor}.{vminor}.{vpatch}{chr(vtag)} build={year}-{month:02d}")
    pos = start
    total = 0
    n = 0
    with (work / "payload" / "firmware.bin").open("wb") as out:
        while True:
            (size,) = struct.unpack_from(">I", data, 0x30 + 4 * n)
            if not size:
                break
            block = data[pos:pos + size]
            rar = work / "rar" / f"{n:02d}.rar"
            rar.write_bytes(block)
            assert block[:7] == b"Rar!\x1a\x07\x00", f"chunk {n} is not RAR3"
            chunk = subprocess.check_output(["7z", "x", "-so", str(rar)])
            (usize,) = struct.unpack_from("<I", block, 31)   # FILE_HEAD unpacked size
            (crc,) = struct.unpack_from("<I", block, 36)     # FILE_HEAD file CRC32
            assert len(chunk) == usize and zlib.crc32(chunk) == crc, f"chunk {n} mismatch"
            out.write(chunk)
            total += len(chunk)
            pos += size
            n += 1
    tail = data[pos:]
    (work / "payload" / "tail.bin").write_bytes(tail)
    print(f"chunks={n} flash_image={total} bytes "
          f"sha256={hashlib.sha256((work / 'payload' / 'firmware.bin').read_bytes()).hexdigest()}")
    print(f"tail={len(tail)} bytes at {pos:#x} (packed end {start + packed:#x})")
    assert pos == start + packed


if __name__ == "__main__":
    main()
