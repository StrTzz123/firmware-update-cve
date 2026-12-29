#!/usr/bin/env python3
"""Scratch copy of libsal.so.0.0 whose sal_sys_boardConf_get() returns a fixed device identity.

sal_sys_fwImageVer_check() starts with sal_sys_boardConf_get(&boardConf), which copies the
running device's board table out of the flash-backed configuration database (SysV shared
memory "/cfgshm", filled by the vendor init from the switch ASIC driver). Under qemu-user that
database does not exist ("[SHM] shm open fail"), so the function returns -1 for every image
before it has looked at a single byte. For the lab run only, the body of sal_sys_boardConf_get
(0x234c0) is replaced by:  strcpy(buf+0x48, "V2.90(AAZI.4)"); return 0;   (the caller zeroes the struct)
i.e. the identity of a GS1900-10HP (model code AAZI) running this very firmware. Field +0x48
is the firmware version string; the model code that the verifier compares against is simply
version+6 ("AAZI"), both read from this struct by the unmodified sal_sys_fwImageVer_check.

The two verification functions are NOT touched: every changed byte lies inside
sal_sys_boardConf_get() (0x234c0..0x23500).

Usage: make_boardconf_shim.py <libsal.so.0.0> <output copy>
"""
import struct
import sys

from elftools.elf.elffile import ELFFile

FUNC = 0x234C0                  # sal_sys_boardConf_get
NEXT = 0x23500                  # sal_sys_boardModelId_get
IDENT = b"V2.90(AAZI.4)".ljust(20, b"\0")   # struct offset 0x48; model code = bytes 6..10 = "AAZI"
OFF = 0x48


def lui(rt, imm):
    return 0x3C000000 | (rt << 16) | (imm & 0xFFFF)


def ori(rt, rs, imm):
    return 0x34000000 | (rs << 21) | (rt << 16) | (imm & 0xFFFF)


def addiu(rt, rs, imm):
    return 0x24000000 | (rs << 21) | (rt << 16) | (imm & 0xFFFF)


def addu(rd, rs, rt):
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x21


def lw(rt, off, rs):
    return 0x8C000000 | (rs << 21) | (rt << 16) | (off & 0xFFFF)


def sw(rt, off, rs):
    return 0xAC000000 | (rs << 21) | (rt << 16) | (off & 0xFFFF)


ZERO, V0, A0, A1, A2, T8, T9, S0, SP, RA, GP = 0, 2, 4, 5, 6, 24, 25, 16, 29, 31, 28
NOP = 0
JALR_T9, JR_RA = (T9 << 21) | (31 << 11) | 0x09, 0x03E00008


def main():
    src, dst = sys.argv[1], sys.argv[2]
    raw = bytearray(open(src, "rb").read())
    with open(src, "rb") as fh:
        elf = ELFFile(fh)
        sym = elf.get_section_by_name(".dynsym")
        f = elf.get_section_by_name(".dynsym").get_symbol_by_name("sal_sys_boardConf_get")[0]
        assert f["st_value"] == FUNC and elf.get_section_by_name(".dynsym").get_symbol_by_name(
            "sal_sys_boardModelId_get")[0]["st_value"] == NEXT
        seg = [s for s in elf.iter_segments()
               if s["p_type"] == "PT_LOAD" and s["p_vaddr"] <= FUNC < s["p_vaddr"] + s["p_filesz"]][0]
        fo = FUNC - seg["p_vaddr"] + seg["p_offset"]
    prologue = [struct.unpack(">I", raw[fo + 4 * k:fo + 4 * k + 4])[0] for k in range(3)]
    assert prologue[0] & 0xFFFF0000 == lui(GP, 0) and prologue[2] == addu(GP, GP, T9), [hex(x) for x in prologue]
    # No call, no callee-saved register, hence no $gp prologue is needed; the caller has
    # already zeroed the struct. 16 instructions = exactly the original body size.
    code = []
    for k in range(0, len(IDENT), 4):          # strcpy(buf + 0x48, "V2.90(AAZI.4)") built from immediates
        w = struct.unpack(">I", IDENT[k:k + 4])[0]
        code.append(lui(T8, w >> 16))
        if w & 0xFFFF:
            code.append(ori(T8, T8, w & 0xFFFF))
        code.append(sw(T8, OFF + k, A0))
    code += [NOP, JR_RA, addu(V0, ZERO, ZERO)]  # nop pads to the original 16-instruction body
    blob = b"".join(struct.pack(">I", w) for w in code)
    assert FUNC + len(blob) <= NEXT and len(IDENT) == 20 and IDENT.endswith(b"\0")
    patched = bytearray(raw)
    patched[fo:fo + len(blob)] = blob
    diff = [i for i, (a, b) in enumerate(zip(raw, patched)) if a != b]
    assert diff and fo <= diff[0] and diff[-1] < fo + len(blob), "changes outside sal_sys_boardConf_get"
    with open(dst, "wb") as fh:
        fh.write(patched)
    print("%d bytes (of %d) written over sal_sys_boardConf_get() at 0x%x (file offset 0x%x); "
          "%d bytes differ, all within 0x%x..0x%x" % (len(blob), NEXT - FUNC, FUNC, fo, len(diff), diff[0], diff[-1]))


if __name__ == "__main__":
    main()
