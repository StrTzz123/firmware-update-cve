#!/usr/bin/env python3
"""Unpack the BDCOM BDCO-v3 container of B10-25 (vendor file is only read) and recompute its integrity values.

usage: unpack_bdco.py <vendor.bin> <outdir>

  [0x0000000 .. 0x0002040)  header: magic 'BDCO', type 3, load = entry = 0x80008000, compressed length
                            (0x10), header size (0x14), version bytes (0x18), field 0x20, file CRC (0x24),
                            checksum-method flag (0x28, must be 0), compression method (0x2C = 1),
                            512 x u16 block lengths (0x30), 512 x u16 block CRCs (0x1030)
  [0x0002040 .. 0x050C9C3)  510 proprietary-LZ blocks -> runtime VxWorks image (16,683,232 bytes)  -> system.bin
  [0x050C9C3 .. 0x050C9CB)  8 bytes, then the Boot ROM module rom.bin (512 KiB, reset vectors + nested BDCO header
                            at +0x10 + zlib stream at 0x510DFC)                                              -> rom.bin
  zlib [0x510DFC .. 0x5674D5) -> Boot ROM application, 1,019,264 bytes, link base 0x84000000           -> bootstrap.bin

The blocks are expanded by running the vendor decoder 0x8400D0D4 from bootstrap.bin under Unicorn (bootemu.py
supplies malloc/free only). Every recomputation below uses zlib/hashlib only, i.e. is reproducible by anyone.
"""
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bootemu
from bootemu import BootRom, DECODER, P
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_PC,
                                UC_MIPS_REG_V0)

BLKIN, BLKOUT = 0x87300000, 0x87400000


def crc_raw(b):
    return zlib.crc32(b) ^ 0xFFFFFFFF


def main():
    vendor, out = Path(sys.argv[1]), Path(sys.argv[2])
    F = vendor.read_bytes()
    sha = hashlib.sha256(F).hexdigest()
    magic, typ, entry, load, clen, hsize = struct.unpack_from(">4s5I", F)
    assert (magic, typ, entry, load, clen, hsize) == (b"BDCO", 3, 0x80008000, 0x80008000, 0x50A983, 0x2040)
    start, end = hsize, hsize + clen
    sizes = struct.unpack_from(">512H", F, 0x30)
    crcs = struct.unpack_from(">512H", F, 0x1030)
    stored_file = struct.unpack_from(">I", F, 0x24)[0]
    calc_file = crc_raw(F[:0x24] + bytes(4) + F[0x28:end])
    assert F[0x28:0x2C] == bytes(4) and F[0x2C:0x30] == b"\0\0\0\1"
    print(f"{vendor.name}: {len(F)} bytes, sha256 {sha}")
    print(f"BDCO v{typ}: load={load:#x} entry={entry:#x} compressed stream [{start:#x},{end:#x}) = {clen} bytes, "
          f"checksum method flag (0x28) = 0, compression method (0x2C) = 1")
    print(f"file CRC (header 0x24) = {stored_file:08x}; recomputed raw CRC-32 over header(0x24 zeroed)+stream "
          f"= {calc_file:08x} -> {'MATCH' if stored_file == calc_file else 'MISMATCH'}")
    nblk = sum(1 for n in sizes if n)
    print(f"block tables: {nblk} used entries of 512; sum of block lengths = {sum(n for n in sizes if n)} "
          f"(header 0x10 = {clen}) -> {'MATCH' if sum(n for n in sizes if n) == clen else 'MISMATCH'}")
    romoff = end + 8
    rom = F[romoff:]
    assert len(rom) == 0x80000
    z = zlib.decompressobj()
    boot = z.decompress(F[0x510DFC:], 2 << 20)
    assert z.eof and len(boot) == 1019264
    (out / "unpacked").mkdir(parents=True, exist_ok=True)
    (out / "unpacked" / "rom.bin").write_bytes(rom)
    (out / "unpacked" / "bootstrap.bin").write_bytes(boot)
    (out / "unpacked" / "header.bin").write_bytes(F[:start])
    print(f"Boot ROM module rom.bin [{romoff:#x},{len(F):#x}) = {len(rom)} bytes; nested 'BDCO' at +{rom.find(b'BDCO'):#x}; "
          f"zlib [0x510dfc,{len(F) - len(z.unused_data):#x}) -> bootstrap.bin {len(boot)} bytes "
          f"(sha256 {hashlib.sha256(boot).hexdigest()})")
    br = BootRom(boot)
    br.setup_common()
    system, bad, p = bytearray(), [], start
    for ix, n in enumerate(sizes):
        if not n:
            break
        blk = F[p:p + n]
        chk = crc_raw(blk) & 0xFFFF
        if chk != crcs[ix]:
            bad.append(ix)
        br.uc.mem_write(P(BLKIN), blk)
        for r, v in ((UC_MIPS_REG_A0, BLKIN), (UC_MIPS_REG_A1, n), (UC_MIPS_REG_A2, BLKOUT)):
            br.uc.reg_write(r, v)
        br.run(DECODER)
        n_out = br.uc.reg_read(UC_MIPS_REG_V0)
        assert br.uc.reg_read(UC_MIPS_REG_PC) == bootemu.STOP and n_out == (int.from_bytes(blk[:2], "big") or 0x8000)
        system += br.uc.mem_read(P(BLKOUT), n_out)
        p += n
    assert p == end and ix == nblk and not bad
    (out / "unpacked" / "system.bin").write_bytes(system)
    print(f"{nblk} blocks decoded by vendor decoder {DECODER:#x}: all block CRCs (low 16 bits of raw CRC-32) match, "
          f"{len(system)} bytes runtime image (sha256 {hashlib.sha256(system).hexdigest()})")
    print(f"raw CRC-32 of the decompressed image = {crc_raw(system):08x}, header field 0x20 = "
          f"{struct.unpack_from('>I', F, 0x20)[0]:08x} (not compared by the loader, not reproduced)")
    (out / "unpacked" / "unpack.json").write_text(json.dumps({
        "vendor": vendor.name, "vendor_sha256": sha, "vendor_bytes": len(F), "compressed_len": clen,
        "file_crc_0x24": f"{stored_file:08x}", "file_crc_recomputed": f"{calc_file:08x}", "blocks": nblk,
        "system_sha256": hashlib.sha256(system).hexdigest(), "system_bytes": len(system),
        "bootstrap_sha256": hashlib.sha256(boot).hexdigest(), "bootstrap_bytes": len(boot),
        "rom_sha256": hashlib.sha256(rom).hexdigest(), "rom_bytes": len(rom)}, indent=1) + "\n")
    print("wrote", out / "unpacked")


if __name__ == "__main__":
    main()
