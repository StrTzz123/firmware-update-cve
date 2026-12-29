#!/usr/bin/env python3
"""Level-2 dynamic verification of unmodified root/obi/obiapp ARM machine code
for Skyline_FW_PKG0 manifest checks using Unicorn (ARM32 LE):
  - hdr_check @ 0x6c574(offset=0x28, hdr_ptr, len=1024)
  - sec_check @ 0x6c6cc(sec_ptr, sec_size)
Loads all PT_LOAD segments of obiapp unmodified (including internal MD5 routines
0x1b90cc/0x1b9c84/0x1b9d50, .data salt @ 0x5754e8, and .rodata S-box @ 0x2d7e6f)
and hooks only external PLT stubs (memcpy/memset/strlen/memcmp/syslog).
Read-only verification: writes no firmware files and touches no network/device.

Usage: python3 verify_manifest_emu.py /path/to/obiapp /path/to/OBi_Edition-6-4-3-10072.fw
"""
import hashlib, os, struct, sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (
    UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC
)
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from forge_manifest import header_digest, u32

PLT_MEMCPY = 0x14A6C
PLT_MEMSET = 0x13C5C
PLT_STRLEN = 0x14AD8
PLT_MEMCMP = 0x14F1C
FN_SYSLOG  = 0x76980
RET_SENTINEL = 0x0FFF0000
BUF_BASE     = 0x20000000
STACK_TOP    = 0x1FFF0000

def make_emu(elf_bytes: bytes) -> Uc:
    mu = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    e_phoff, _, _, _, e_phentsize, e_phnum = struct.unpack_from("<IHHIII", elf_bytes, 28)[:6]
    e_phoff = struct.unpack_from("<I", elf_bytes, 28)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", elf_bytes, 42)
    for i in range(e_phnum):
        p_type, p_off, p_vaddr, _, p_filesz, p_memsz, _, _ = struct.unpack_from("<8I", elf_bytes, e_phoff + i * e_phentsize)
        if p_type != 1 or p_memsz == 0:
            continue
        lo = p_vaddr & ~0xFFF
        hi = (p_vaddr + p_memsz + 0xFFF) & ~0xFFF
        mu.mem_map(lo, hi - lo)
        mu.mem_write(p_vaddr, elf_bytes[p_off : p_off + p_filesz])
    mu.mem_map(RET_SENTINEL, 0x1000)
    mu.mem_map(STACK_TOP - 0x40000, 0x40000)
    mu.mem_map(BUF_BASE, 0x03000000)  # 48 MiB scratch for package sections

    def hook_plt(uc, address, size, user_data):
        r0 = uc.reg_read(UC_ARM_REG_R0)
        r1 = uc.reg_read(UC_ARM_REG_R1)
        r2 = uc.reg_read(UC_ARM_REG_R2)
        lr = uc.reg_read(UC_ARM_REG_LR)
        if address == PLT_MEMCPY:
            uc.mem_write(r0, bytes(uc.mem_read(r1, r2)))
            uc.reg_write(UC_ARM_REG_PC, lr)
        elif address == PLT_MEMSET:
            uc.mem_write(r0, bytes([r1 & 0xFF]) * r2)
            uc.reg_write(UC_ARM_REG_PC, lr)
        elif address == PLT_STRLEN:
            raw = bytes(uc.mem_read(r0, 256))
            uc.reg_write(UC_ARM_REG_R0, raw.index(0))
            uc.reg_write(UC_ARM_REG_PC, lr)
        elif address == PLT_MEMCMP:
            a = bytes(uc.mem_read(r0, r2))
            b = bytes(uc.mem_read(r1, r2))
            uc.reg_write(UC_ARM_REG_R0, 0 if a == b else (1 if a > b else 0xFFFFFFFF))
            uc.reg_write(UC_ARM_REG_PC, lr)
        elif address == FN_SYSLOG:
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.reg_write(UC_ARM_REG_PC, lr)

    for addr in (PLT_MEMCPY, PLT_MEMSET, PLT_STRLEN, PLT_MEMCMP, FN_SYSLOG):
        mu.hook_add(UC_HOOK_CODE, hook_plt, begin=addr, end=addr + 4)
    return mu

def call_hdr_check(mu: Uc, hdr1024: bytes) -> int:
    assert len(hdr1024) == 1024
    mu.mem_write(BUF_BASE, hdr1024)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL)
    mu.reg_write(UC_ARM_REG_R0, 0x28)
    mu.reg_write(UC_ARM_REG_R1, BUF_BASE)
    mu.reg_write(UC_ARM_REG_R2, 1024)
    mu.emu_start(0x6C574, RET_SENTINEL)
    return mu.reg_read(UC_ARM_REG_R0)

def call_sec_check(mu: Uc, sec_bytes: bytes, declared_size: int) -> int:
    mu.mem_write(BUF_BASE, sec_bytes)
    mu.reg_write(UC_ARM_REG_SP, STACK_TOP - 0x100)
    mu.reg_write(UC_ARM_REG_LR, RET_SENTINEL)
    mu.reg_write(UC_ARM_REG_R0, BUF_BASE)
    mu.reg_write(UC_ARM_REG_R1, declared_size)
    mu.emu_start(0x6C6CC, RET_SENTINEL)
    return mu.reg_read(UC_ARM_REG_R0)

def main():
    obi_path, fw_path = sys.argv[1], sys.argv[2]
    obi = open(obi_path, "rb").read()
    fw = open(fw_path, "rb").read()
    print(f"obiapp : {os.path.basename(obi_path)} ({len(obi)} B, sha256={hashlib.sha256(obi).hexdigest()[:16]}...)")
    print(f"package: {os.path.basename(fw_path)} ({len(fw)} B, sha256={hashlib.sha256(fw).hexdigest()[:16]}...)")
    mu = make_emu(obi)
    salt_mem = bytes(mu.mem_read(0x5754E8, 20)).split(b"\0")[0]
    print(f"loaded .data @0x5754e8 salt = {salt_mem!r} (len={len(salt_mem)})")

    rc_orig = call_hdr_check(mu, fw[:0x400])
    print(f"[case 1] original header (sec1 type=3, dst=0x08400000)         -> obiapp hdr_check@0x6c574 = {rc_orig} ({'ACCEPTED' if rc_orig == 1 else 'REJECTED'})")

    tampered = bytearray(fw[:0x400])
    e1 = 0xC0 + 0x40 * 1
    tampered[e1] = 5
    tampered[e1 + 8 : e1 + 12] = struct.pack("<I", 0x00800000)
    rc_bad = call_hdr_check(mu, bytes(tampered))
    print(f"[case 2] re-typed header (sec1 type=3->5, digest untouched)    -> obiapp hdr_check@0x6c574 = {rc_bad} ({'ACCEPTED' if rc_bad == 1 else 'REJECTED'})")

    forged = bytearray(tampered)
    forged[0x28:0x38] = header_digest(forged)
    rc_forged = call_hdr_check(mu, bytes(forged))
    print(f"[case 3] forged header   (sec1 type=3->5, salted MD5 updated)  -> obiapp hdr_check@0x6c574 = {rc_forged} ({'ACCEPTED' if rc_forged == 1 else 'REJECTED'})")

    for idx in range(u32(fw, 0x80)):
        e = 0xC0 + 0x40 * idx
        off, dst, sz = u32(forged, e + 4), u32(forged, e + 8), u32(forged, e + 0xC)
        rc_sec = call_sec_check(mu, fw[off : off + sz], sz)
        print(f"         section {idx} (manifest type={forged[e]}, dst=0x{dst:08x}, size=0x{sz:x}) -> obiapp sec_check@0x6c6cc = {rc_sec} ({'ACCEPTED' if rc_sec == 1 else 'REJECTED'})")
    rc_trunc = call_sec_check(mu, fw[0x400 : 0x400 + 0x1000], 0x1000)
    print(f"[case 4] control: truncated size (0x1000 != preamble+0x3c)     -> obiapp sec_check@0x6c6cc = {rc_trunc} ({'ACCEPTED' if rc_trunc == 1 else 'REJECTED'})")
    assert (rc_orig, rc_bad, rc_forged, rc_trunc) == (1, 0, 1, 0)

if __name__ == "__main__":
    main()
