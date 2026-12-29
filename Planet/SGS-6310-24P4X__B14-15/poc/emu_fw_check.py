#!/usr/bin/env python3
"""Function-level emulation of the Planet SGS-6310-24P4X firmware-upgrade check (Unicorn, MIPS32 BE).

The switch runs a monolithic big-endian VxWorks image that neither qemu-system (no board
model, see emulation_evidence/) nor qemu-user can bring up to a shell / web UI. Here the
vendor's own integrity-check code is executed directly from the unpacked flash image,
mapped at its runtime base (runtime VA = flash offset + 0x80010000):

  0x8028921c  check(buf, size)        "BDCO" magic / min length / TLV walk / model string
    0x80288f68  sha_tail(buf, size)   last 64 bytes (lowercase hex) == hex(SHA256(buf, size-64))
  0x80dca244  tftpd caller: rc -> error message via jump table @0x81272f4c (rc == 0: accepted)

Unmodified vendor code executes for every security-relevant step (memcpy, strstr, strlen,
strcmp, sprintf "%02x", SHA256_Init/Update/Final). Only VxWorks OS services are stubbed:
a taskIdCurrent-style helper, the task memory-pool switch/restore helpers, and printf().

Note: unicorn 2.1.4 segfaults on an un-chunked run of this image (direct TB chaining), so
emu_start() is driven in fixed-size instruction chunks - a plain stop/resume of the same
CPU state; identical results were obtained with 2M, 10M and 100M instruction chunks.

Usage: emu_fw_check.py <flash_image.bin> <image_dir> [--json out.json] [--only a.bin b.bin ...]
"""
import argparse
import hashlib
import json
import time
from pathlib import Path

from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_BIG_ENDIAN, UC_MODE_MIPS32, UC_HOOK_CODE, UC_HOOK_MEM_UNMAPPED
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3,
                                UC_MIPS_REG_GP, UC_MIPS_REG_PC, UC_MIPS_REG_RA, UC_MIPS_REG_SP,
                                UC_MIPS_REG_V0, UC_MIPS_REG_V1)

BASE = 0x80010000                 # flash image runtime base
RAM_SIZE = 0x04000000             # image + zero-filled .bss + scratch (64 MiB)
BUF = 0x82000000                  # uploaded file buffer
FAKE_TASK = 0x83000000            # zeroed pseudo TCB (fields 0x74 / 0x7c = 0)
STACK_TOP = 0x83FF0000
STOP = 0x81FF0000                 # mapped, never executed: return address of check()
GP_INIT = 0x81AE64F0              # $gp taken from the vendor crash dump (emulation_evidence/console.log)
CHUNK = 50_000_000                # instructions per emu_start() call

CHECK, SHACHK = 0x8028921C, 0x80288F68
SHA256, SHA_INIT, SHA_UPDATE, SHA_FINAL = 0x80F144E0, 0x80F11658, 0x80F14360, 0x80F14140
MEMCPY, MEMSET, STRSTR, STRLEN, STRCMP, SPRINTF = 0x80E4B7C8, 0x80E4B828, 0x80E4BE74, 0x80E4BC78, 0x80E4B8D8, 0x80E5D5EC
TASK_CUR, POOL_SAVE, POOL_SET, POOL_ID_GET, POOL_ID_RESTORE = 0x80E9EBD8, 0x80E9ECBC, 0x80E9DFFC, 0x80759228, 0x80759278
DISPATCH, PRINTF, ACCEPTED = 0x80DCA244, 0x8077DBE0, 0x80DC9A78
CMP_CALLSITE = 0x802891E8          # delay slot of `jal strcmp` (0x802891e4): move $a1,$v1; a0 = stored tail
                                   # digest, v1 = hex(SHA256()) built by sprintf "%02x" x32

TRACED = {
    CHECK: "check()", SHACHK: "sha_tail()", SHA256: "SHA256()",
    SHA_INIT: "SHA256_Init()", SHA_UPDATE: "SHA256_Update()", SHA_FINAL: "SHA256_Final()",
    MEMCPY: "memcpy()", MEMSET: "memset()", STRSTR: "strstr()", STRLEN: "strlen()",
    STRCMP: "strcmp()", SPRINTF: "sprintf()",
}
STUBS = {TASK_CUR: "taskIdCurrent", POOL_SAVE: "taskPoolSave", POOL_SET: "taskPoolSet",
         POOL_ID_GET: "taskPoolIdGet", POOL_ID_RESTORE: "taskPoolIdRestore", PRINTF: "printf"}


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
        self.trace, self.printed, self.cmp = {}, None, None
        for addr in list(TRACED) + list(STUBS):
            uc.hook_add(UC_HOOK_CODE, self._at, begin=addr, end=addr, user_data=addr)
        uc.hook_add(UC_HOOK_CODE, self._cmp_args, begin=CMP_CALLSITE, end=CMP_CALLSITE)
        uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._unmapped)

    def _cstr(self, va):
        return bytes(self.uc.mem_read(P(va), 96)).split(b"\0")[0].decode("latin1")

    def _unmapped(self, uc, access, address, size, value, data):
        pc = uc.reg_read(UC_MIPS_REG_PC)
        raise RuntimeError(f"unmapped access type={access} addr={address:#010x} pc={pc:#010x}")

    def _ret(self, value):
        self.uc.reg_write(UC_MIPS_REG_V0, value & 0xFFFFFFFF)
        self.uc.reg_write(UC_MIPS_REG_PC, self.uc.reg_read(UC_MIPS_REG_RA))

    def _at(self, uc, address, size, data):
        addr = data
        if addr in TRACED:                             # vendor functions: only counted, executed unmodified
            name = TRACED[addr]
            self.trace[name] = self.trace.get(name, 0) + 1
            return
        a0, a1 = uc.reg_read(UC_MIPS_REG_A0), uc.reg_read(UC_MIPS_REG_A1)
        if addr == TASK_CUR:                           # VxWorks OS helpers are stubbed below
            self._ret(FAKE_TASK)
        elif addr == POOL_SAVE:                      # (task, int *save) -> *save = task->0x74
            uc.mem_write(P(a1), bytes(uc.mem_read(P(a0 + 0x74), 4)))
            self._ret(0)
        elif addr == POOL_SET:                       # (task, pool) -> task->0x74 = pool
            uc.mem_write(P(a0 + 0x74), int(a1 & 0xFFFFFFFF).to_bytes(4, "big"))
            self._ret(0)
        elif addr == POOL_ID_GET:
            self._ret(1)
        elif addr == POOL_ID_RESTORE:
            self._ret(0)
        elif addr == PRINTF:                         # printf(fmt, ...) - only plain strings reach here
            self.printed = self._cstr(a0)
            uc.emu_stop()

    def _cmp_args(self, uc, address, size, data):     # executed once per digest comparison
        self.cmp = (self._cstr(uc.reg_read(UC_MIPS_REG_A0)), self._cstr(uc.reg_read(UC_MIPS_REG_V1)))

    def _exec(self, begin, until):
        """Run until `until` is reached or a stub calls emu_stop(); chunked (see module docstring)."""
        pc = begin
        for _ in range(400):
            self.uc.emu_start(pc, until, count=CHUNK)
            pc = self.uc.reg_read(UC_MIPS_REG_PC)
            if pc == until or self.printed is not None:
                return
        raise RuntimeError("emulation did not terminate")

    def run(self, blob: bytes):
        uc, self.trace, self.printed, self.cmp = self.uc, {}, None, None
        for reg in (UC_MIPS_REG_V0, UC_MIPS_REG_V1, UC_MIPS_REG_A0, UC_MIPS_REG_A1,
                    UC_MIPS_REG_A2, UC_MIPS_REG_A3):
            uc.reg_write(reg, 0)
        uc.reg_write(UC_MIPS_REG_GP, GP_INIT)
        uc.mem_write(P(FAKE_TASK), b"\0" * 0x100)
        uc.mem_write(P(BUF), blob)
        uc.reg_write(UC_MIPS_REG_SP, STACK_TOP - 0x2000)
        uc.reg_write(UC_MIPS_REG_RA, STOP)
        uc.reg_write(UC_MIPS_REG_A0, BUF)
        uc.reg_write(UC_MIPS_REG_A1, len(blob))
        t0 = time.time()
        self._exec(CHECK, STOP)
        rc = s32(uc.reg_read(UC_MIPS_REG_V0))
        result = {"size": len(blob), "rc": rc, "seconds": round(time.time() - t0, 1), "trace": dict(self.trace)}
        if self.cmp:
            result["stored_digest"], result["vendor_sha256"] = self.cmp
        if rc == 0:
            result.update(verdict="ACCEPTED", message="rc=0 -> caller continues (write image / apply)")
        else:
            # Re-enter the real tftpd caller at its rc dispatch (beqz / jump table / jr) and stop at printf().
            self.printed = None
            uc.reg_write(UC_MIPS_REG_V0, rc & 0xFFFFFFFF)
            uc.reg_write(UC_MIPS_REG_SP, STACK_TOP - 0x2000)
            self._exec(DISPATCH, ACCEPTED)
            result.update(verdict="REJECTED", message=self.printed or "<no printf reached>")
        return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("flash_image")
    ap.add_argument("image_dir")
    ap.add_argument("--json")
    ap.add_argument("--only", nargs="*")
    a = ap.parse_args()
    image = Path(a.flash_image).read_bytes()
    emu = Emu(image)
    print(f"flash image {Path(a.flash_image).name}: {len(image)} bytes sha256={hashlib.sha256(image).hexdigest()}")
    print(f"unicorn MIPS32 BE: check={CHECK:#x} sha_tail={SHACHK:#x} SHA256={SHA256:#x} "
          f"dispatch={DISPATCH:#x} printf={PRINTF:#x}")
    rows = []
    for f in sorted(Path(a.image_dir).glob("*.bin")):
        if a.only and f.name not in a.only:
            continue
        blob = f.read_bytes()
        r = emu.run(blob)
        r.update(file=f.name, file_sha256=hashlib.sha256(blob).hexdigest())
        rows.append(r)
        print(f"{f.name:26s} size={r['size']:8d} rc={r['rc']:3d} {r['verdict']:8s} [{r['seconds']:5.1f}s] {r['message'].rstrip()}")
        if "vendor_sha256" in r:
            print(f"{'':26s}   strcmp: stored={r['stored_digest']}")
            print(f"{'':26s}           sha256()={r['vendor_sha256']}  (SHA256_Update calls: {r['trace'].get('SHA256_Update()')})")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1) + "\n")


if __name__ == "__main__":
    main()
