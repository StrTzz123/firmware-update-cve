#!/usr/bin/env python3
"""Function-level emulation of the BDCOM image validator (Unicorn, MIPS32 big-endian).

The S2900-48P6X firmware is one monolithic VxWorks image (flash offset + 0x80010000 = runtime VA)
that neither the IotAgentQemu harness (`UnsupportedArch`) nor a hand-built `qemu-system-mips -M malta`
brings up to its web UI / CLI (see emulation_evidence/). The vendor's own image-check routine is
therefore executed directly from the unpacked flash image:

  0x80266044  check_image(buf, len)
                 len < 0x2040                    ->  1
                 *(u32*)buf != 0x4244434F 'BDCO'  ->  2
                 buf[4] (format version) == 0    ->  3
                 TLV walk from buf[0x10] + buf[0x14]; no TLV 0xC -> 4; malformed -> -2 / -3
                 stored = *(u32*)(TLV_0xC + 8)
                 stored != crc32(buf, len - 0xC)  -> -4     (jal 0x80260810 @0x8026623c)
                 else                             ->  0
  0x80260810  crc32(buf, len)   init 0xFFFFFFFF, table 0x81665E70 (poly 0xEDB88320), no final xor

Only these two vendor functions plus the vendor memcpy (0x80f86078) run; nothing is stubbed.
unicorn 2.1.4 crashes on an un-chunked emu_start() for this image, so the run is driven in
instruction chunks (plain stop/resume of the same CPU state).

Usage: emu_check_image.py <flash_image.bin> <image_dir> [--json out.json] [--only a.bin ...]
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_BIG_ENDIAN, UC_MODE_MIPS32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_FP, UC_MIPS_REG_GP,
                                UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_V0)

BASE = 0x80010000                 # flash image runtime base
RAM_SIZE = 0x04000000             # 64 MiB
BUF = 0x82000000                  # image buffer handed to check_image()
STACK_TOP = 0x83FF0000
STOP = 0x81FF0000                 # mapped, never executed: return address of check_image()
GP_INIT = 0x81C310B0              # $gp of the running system (crash dump in emulation_evidence/console.log)
CHUNK = 20_000_000                # instructions per emu_start() call

CHECK, CRC32 = 0x80266044, 0x80260810
CRC_CALLSITE = 0x8026623C          # jal crc32 ; delay slot 0x80266240 sets $a1 = len - tlvSize
CMP_SITE = 0x80266248              # after the return: fp+0x10 = stored value, fp+0x14 = computed crc
UNALIGNED_LW = 0x80266224          # lw $v0, ($v0): loads the stored CRC from an unaligned file offset

MEANING = {0: "accepted", 1: "len < 0x2040", 2: "bad magic", 3: "format version 0", 4: "no CRC TLV (0xC)",
           -1: "NULL buffer / len <= 0", -2: "truncated TLV", -3: "CRC TLV exceeds file", -4: "CRC32 mismatch"}


def P(va):
    """Unicorn applies the MIPS kseg0 -> physical translation: map/read/write via the physical alias."""
    return va & 0x1FFFFFFF


def s32(v):
    return v - 0x100000000 if v & 0x80000000 else v


class Emu:
    def __init__(self, image: bytes):
        uc = self.uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(P(BASE), RAM_SIZE)
        uc.mem_write(P(BASE), image)
        uc.hook_add(UC_HOOK_CODE, self._at_crc, begin=CRC32, end=CRC32)
        uc.hook_add(UC_HOOK_CODE, self._at_cmp, begin=CMP_SITE, end=CMP_SITE)
        uc.hook_add(UC_HOOK_CODE, self._unaligned_lw, begin=UNALIGNED_LW, end=UNALIGNED_LW)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)
        self.crc_args = self.values = self.unaligned_lw = None

    def _unaligned_lw(self, uc, address, size, data):
        """stored = *(u32*)(buf + pos): pos is not 4-byte aligned (TLV 0xC header + 8 = ...af + 8).
        Unicorn aborts an unaligned `lw` (UC_ERR_READ_UNALIGNED) although the MIPS32r2 InterAptiv
        core / VxWorks fixup executes it, so exactly this one load is done byte-wise here."""
        addr = uc.reg_read(UC_MIPS_REG_V0)
        uc.reg_write(UC_MIPS_REG_V0, int.from_bytes(uc.mem_read(P(addr), 4), "big"))
        self.unaligned_lw = f"{UNALIGNED_LW:#x}: lw $v0, ({addr:#x})"       # buf + pos
        uc.reg_write(UC_MIPS_REG_PC, address + 4)

    def _unmapped(self, uc, access, address, size, value, data):
        raise RuntimeError(f"unmapped access type={access} addr={address:#010x} "
                           f"pc={uc.reg_read(UC_MIPS_REG_PC):#010x}")

    def _at_crc(self, uc, address, size, data):
        a0, a1 = uc.reg_read(UC_MIPS_REG_A0), uc.reg_read(UC_MIPS_REG_A1)
        self.crc_args = (a0 - BUF, a0 - BUF + s32(a1))     # file offsets fed to crc32()

    def _at_cmp(self, uc, address, size, data):
        fp = uc.reg_read(UC_MIPS_REG_FP)
        stored, computed = struct_be(uc.mem_read(P(fp + 0x10), 4)), struct_be(uc.mem_read(P(fp + 0x14), 4))
        self.values = (stored, computed)

    def run(self, blob: bytes, length: int | None = None):
        uc, self.crc_args, self.values, self.unaligned_lw = self.uc, None, None, None
        length = len(blob) if length is None else length
        uc.mem_write(P(BUF), blob)
        for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_V0):
            uc.reg_write(r, 0)
        uc.reg_write(UC_MIPS_REG_GP, GP_INIT)
        uc.reg_write(UC_MIPS_REG_SP, STACK_TOP - 0x2000)
        uc.reg_write(UC_MIPS_REG_RA, STOP)
        uc.reg_write(UC_MIPS_REG_A0, BUF)
        uc.reg_write(UC_MIPS_REG_A1, length)
        t0 = time.time()
        pc = CHECK
        for _ in range(200):
            uc.emu_start(pc, STOP, count=CHUNK)
            pc = uc.reg_read(UC_MIPS_REG_PC)
            if pc == STOP:
                break
        else:
            raise RuntimeError("emulation did not terminate")
        rc = s32(uc.reg_read(UC_MIPS_REG_V0))
        out = {"size": len(blob), "len_arg": length, "rc": rc, "meaning": MEANING.get(rc, "?"),
               "seconds": round(time.time() - t0, 1)}
        if self.crc_args:
            out["crc_range"] = "file[%#x:%#x] (%d bytes)" % (self.crc_args[0], self.crc_args[1],
                                                              self.crc_args[1] - self.crc_args[0])
        if self.unaligned_lw:
            out["unaligned_lw"] = self.unaligned_lw
        if self.values:
            out["stored_crc"], out["vendor_crc32"] = "%08x" % self.values[0], "%08x" % self.values[1]
        return out


def struct_be(b: bytes) -> int:
    return int.from_bytes(b, "big")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("flash_image")
    ap.add_argument("image_dir")
    ap.add_argument("--json")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--full-with-prefix-len", action="store_true",
                    help="extra row: whole vendor file passed with len = end of the CRC TLV")
    a = ap.parse_args()
    image = Path(a.flash_image).read_bytes()
    emu = Emu(image)
    print(f"flash image {Path(a.flash_image).name}: {len(image)} bytes sha256={hashlib.sha256(image).hexdigest()}")
    print(f"unicorn {__import__('unicorn').__version__} MIPS32 BE: check_image={CHECK:#x} crc32={CRC32:#x} "
          f"(vendor code, nothing stubbed)")
    rows = []
    files = sorted(Path(a.image_dir).glob("*.bin"))
    if a.only:
        files = [f for f in files if f.name in a.only]
    for f in files:
        r = emu.run(f.read_bytes())
        r.update(file=f.name)
        rows.append(r)
        print(f"{f.name:28s} len={r['len_arg']:8d} rc={r['rc']:3d} {r['meaning']:22s} [{r['seconds']:4.1f}s]")
        for k in ("unaligned_lw", "crc_range", "stored_crc", "vendor_crc32"):
            if k in r:
                print(f"{'':28s}   {k} = {r[k]}")
    if a.full_with_prefix_len:
        blob = (Path(a.image_dir) / "vendor_full.bin").read_bytes()
        r = emu.run(blob, length=0x6CA8BB)
        r.update(file="vendor_full.bin (len argument = 0x6CA8BB)")
        rows.append(r)
        print(f"{r['file']:28s} len={r['len_arg']:8d} rc={r['rc']:3d} {r['meaning']:22s} [{r['seconds']:4.1f}s]")
        for k in ("crc_range", "stored_crc", "vendor_crc32"):
            if k in r:
                print(f"{'':28s}   {k} = {r[k]}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
