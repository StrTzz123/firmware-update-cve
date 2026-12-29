#!/usr/bin/env python3
"""Build a Level-2 driver that runs the device's own firmware checker under qemu-mips.

The vendor web-upload program /sqfs/home/web/cgi-bin/httpupload.cgi (MIPS32 BE, uClibc 0.9.28,
non-PIE ET_EXEC) imports exactly the two functions the web upload path calls before an image
is handed to `handler -f fwupgrade`:

    sal_sys_fwImageCrc32_check(const char *path)   /sqfs/lib/libsal.so.0.0 + 0x2c288
    sal_sys_fwImageVer_check  (const char *path)   /sqfs/lib/libsal.so.0.0 + 0x2bdb8

On a scratch copy, the body of `main` (0x4082dc) is replaced by a hand-assembled loop that
prints, for every argv path, the return values of these two *unmodified* library functions.
Everything else is left as shipped: ELF entry (__start), dynamic loader, libc, libsal, libfds.
The copy is built in memory and written only after every field has been asserted.

Usage: make_l2_harness.py <httpupload.cgi> <output copy>
"""
import struct
import sys

from elftools.elf.elffile import ELFFile

MAIN = 0x4082DC
GP_VALUE = 0x10008A90                # _gp of httpupload.cgi
FMT = b"%s | sal_sys_fwImageCrc32_check=0x%08x | sal_sys_fwImageVer_check=0x%08x\n\0"
ZERO, V0, A0, A1, A2, A3, T9 = 0, 2, 4, 5, 6, 7, 25
S0, S1, S2, S3, SP, RA, GP = 16, 17, 18, 19, 29, 31, 28
NOP = 0


def lui(rt, imm):
    return 0x3C000000 | (rt << 16) | (imm & 0xFFFF)


def addiu(rt, rs, imm):
    return 0x24000000 | (rs << 21) | (rt << 16) | (imm & 0xFFFF)


def addu(rd, rs, rt):
    return (rs << 21) | (rt << 16) | (rd << 11) | 0x21


def lw(rt, off, rs):
    return 0x8C000000 | (rs << 21) | (rt << 16) | (off & 0xFFFF)


def sw(rt, off, rs):
    return 0xAC000000 | (rs << 21) | (rt << 16) | (off & 0xFFFF)


def sll(rd, rt, sa):
    return (rt << 16) | (rd << 11) | (sa << 6)


def jalr(rs):
    return (rs << 21) | (31 << 11) | 0x09       # jalr $t9, link address in $ra


def beq(rs, rt, off):
    return 0x10000000 | (rs << 21) | (rt << 16) | (off & 0xFFFF)


JR_RA = 0x03E00008


def hi(va):
    return ((va + 0x8000) >> 16) & 0xFFFF       # %hi, compensating the sign-extension of addiu


def got_offset(elf, name):
    """gp-relative offset of the GOT slot through which the binary calls `name`."""
    sym = elf.get_section_by_name(".dynsym").get_symbol_by_name(name)
    assert sym, name
    stub = sym[0]["st_value"]
    got = elf.get_section_by_name(".got")
    blob, base = got.data(), got["sh_addr"]
    for i in range(0, len(blob) - 3, 4):
        if struct.unpack(">I", blob[i:i + 4])[0] == stub:
            return base + i - GP_VALUE
    raise SystemExit("no GOT slot for %s" % name)


def build(off_crc, off_ver, off_printf):
    code = [
        lui(GP, hi(GP_VALUE)),                  # lui   $gp, %hi(_gp)
        addiu(GP, GP, GP_VALUE & 0xFFFF),       # addiu $gp, $gp, %lo(_gp)      ($gp = 0x10008a90)
        addiu(SP, SP, -0x40),                   # addiu $sp, $sp, -0x40
        sw(RA, 0x3C, SP),
        sw(S0, 0x38, SP), sw(S1, 0x34, SP), sw(S2, 0x30, SP), sw(S3, 0x2C, SP), sw(GP, 0x28, SP),
        addu(S1, ZERO, A1),                     # addu  $s1, $zero, $a1        ; s1 = argv
        addiu(S0, ZERO, 1),                     # addiu $s0, $zero, 1          ; s0 = i = 1
    ]
    loop = len(code)
    code += [
        sll(V0, S0, 2),                         # loop: sll   $v0, $s0, 2
        addu(V0, V0, S1),                       #       addu  $v0, $v0, $s1     ; v0 = &argv[i]
        lw(A0, 0, V0),                          #       lw    $a0, 0($v0)      ; a0 = argv[i]
    ]
    bz = len(code)
    code += [0]                                 #       beqz  $a0, done         (patched below)
    code += [
        lw(GP, 0x28, SP), lw(T9, off_crc, GP), jalr(T9), NOP, lw(GP, 0x28, SP),
        addu(S2, ZERO, V0),                     #       s2 = sal_sys_fwImageCrc32_check(argv[i])
        sll(V0, S0, 2), addu(V0, V0, S1), lw(A0, 0, V0),
        lw(T9, off_ver, GP), jalr(T9), NOP, lw(GP, 0x28, SP),
        addu(S3, ZERO, V0),                     #       s3 = sal_sys_fwImageVer_check(argv[i])
        sll(V0, S0, 2), addu(V0, V0, S1), lw(A1, 0, V0),
    ]
    hi_lo = len(code)
    code += [0, 0]                              # lui $a0, %hi(fmt) ; addiu $a0, $a0, %lo(fmt)
    code += [
        addu(A2, S2, ZERO), addu(A3, S3, ZERO),
        lw(T9, off_printf, GP), jalr(T9), NOP, lw(GP, 0x28, SP),
        addiu(S0, S0, 1),                       #       i++
    ]
    b_idx = len(code)
    code += [beq(ZERO, ZERO, loop - (b_idx + 1)), NOP]      # b loop
    done = len(code)
    code += [addu(V0, ZERO, ZERO), lw(RA, 0x3C, SP), lw(S0, 0x38, SP), lw(S1, 0x34, SP),
             lw(S2, 0x30, SP), lw(S3, 0x2C, SP), JR_RA, addiu(SP, SP, 0x40)]
    code[bz] = beq(A0, ZERO, done - bz - 1)
    while len(code) % 2:                        # 8-byte alignment for the format string
        code.append(NOP)
    fmt_va = MAIN + 4 * len(code)
    code[hi_lo], code[hi_lo + 1] = lui(A0, hi(fmt_va)), addiu(A0, A0, fmt_va & 0xFFFF)
    return b"".join(struct.pack(">I", w) for w in code) + FMT


def main():
    src, dst = sys.argv[1], sys.argv[2]
    raw = bytearray(open(src, "rb").read())
    names = ("sal_sys_fwImageCrc32_check", "sal_sys_fwImageVer_check", "printf")
    with open(src, "rb") as fh:
        elf = ELFFile(fh)
        offs = [got_offset(elf, n) for n in names]
        main_sym = elf.get_section_by_name(".symtab").get_symbol_by_name("main")
        assert main_sym and main_sym[0]["st_value"] == MAIN
        seg = [s for s in elf.iter_segments()
               if s["p_type"] == "PT_LOAD" and s["p_vaddr"] <= MAIN < s["p_vaddr"] + s["p_filesz"]][0]
        off = MAIN - seg["p_vaddr"] + seg["p_offset"]
        e_entry = struct.unpack(">I", raw[0x18:0x1C])[0]
        next_fn = min(s["st_value"] for s in elf.get_section_by_name(".symtab").iter_symbols()
                      if s["st_info"]["type"] == "STT_FUNC" and s["st_value"] > MAIN)
    assert e_entry == 0x408220, hex(e_entry)
    stub = build(*offs)
    assert MAIN + len(stub) < next_fn, "stub overruns main()"
    assert stub[-len(FMT):] == FMT and (len(stub) - len(FMT)) % 8 == 0
    patched = bytearray(raw)
    patched[off:off + len(stub)] = stub
    assert struct.unpack(">I", patched[0x18:0x1C])[0] == e_entry and patched[off:off + 4] == stub[:4]
    with open(dst, "wb") as fh:
        fh.write(patched)
    print("GOT offsets (from _gp 0x%08x): %s" % (GP_VALUE, ", ".join("%s %+#x" % (n, o) for n, o in zip(names, offs))))
    print("stub: %d bytes written over main() at 0x%x (file offset 0x%x); e_entry unchanged (0x%x); "
          "%d bytes differ from vendor" % (len(stub), MAIN, off, e_entry, sum(a != b for a, b in zip(raw, patched))))


if __name__ == "__main__":
    main()
