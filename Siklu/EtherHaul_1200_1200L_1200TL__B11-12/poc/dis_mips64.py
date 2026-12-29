#!/usr/bin/env python3
"""Disassemble a virtual-address range of a big-endian MIPS64 ELF with capstone.

usage: dis.py <elf> <start_hex> <end_hex> [--strings]
Prints "addr:  bytes  mnemonic operands  ; annotation". Addresses are real virtual
addresses (program headers map va -> file offset). Annotations follow the GP-relative
GOT loads to the function symbol (PLT stub / FUNC symbol at the slot's initial value)
and to .rodata strings referenced through a base register + daddiu/addiu.
"""
import struct
import sys

import capstone
from capstone import CS_ARCH_MIPS, CS_MODE_BIG_ENDIAN, CS_MODE_MIPS64


def shdrs(data):
    e_shoff = struct.unpack(">Q", data[0x28:0x30])[0]
    e_shentsize, e_shnum, e_shstrndx = struct.unpack(">HHH", data[0x3A:0x40])
    raw = [struct.unpack(">IIQQQQIIQQ", data[e_shoff + i * e_shentsize: e_shoff + (i + 1) * e_shentsize])
           for i in range(e_shnum)]
    st = raw[e_shstrndx]
    names = data[st[4]: st[4] + st[5]]
    out = {}
    for s in raw:
        out[names[s[0]:].split(b"\0")[0].decode()] = s
    return out, raw


def segments(data):
    e_phoff = struct.unpack(">Q", data[0x20:0x28])[0]
    e_phentsize, e_phnum = struct.unpack(">HH", data[0x36:0x3A])
    segs = []
    for i in range(e_phnum):
        ph = data[e_phoff + i * e_phentsize: e_phoff + (i + 1) * e_phentsize]
        if struct.unpack(">I", ph[0:4])[0] == 1:
            p_offset, p_vaddr, _, p_filesz = struct.unpack(">QQQQ", ph[8:40])
            segs.append((p_vaddr, p_offset, p_filesz))
    return segs


def v2o(segs, va):
    for vaddr, off, filesz in segs:
        if vaddr <= va < vaddr + filesz:
            return off + (va - vaddr)
    raise ValueError("va 0x%x not file-backed" % va)


def func_syms(data, raw):
    res = {}
    for s in raw:
        if s[1] in (2, 11) and s[9] == 24:  # SHT_SYMTAB / SHT_DYNSYM
            strsec = raw[s[6]]
            strtab = data[strsec[4]: strsec[4] + strsec[5]]
            for i in range(s[4], s[4] + s[5], 24):
                st_name, st_info, st_other, st_shndx, st_value, st_size = struct.unpack(">IBBHQQ", data[i:i + 24])
                if st_info & 0xF == 2 and st_value:  # FUNC
                    res[st_value] = strtab[st_name:].split(b"\0")[0].decode()
    return res


def main():
    elf, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    data = open(elf, "rb").read()
    assert data[:4] == b"\x7fELF" and data[4] == 2 and data[5] == 2, "expected ELF64 big-endian"
    secs, raw = shdrs(data)
    segs = segments(data)
    fsyms = func_syms(data, raw)
    off = v2o(segs, start)
    if "--gp" in sys.argv:  # explicit override (needed for ranges that do not start at a prologue)
        gp = int(sys.argv[sys.argv.index("--gp") + 1], 16)
    elif ".reginfo" in secs:
        gp = struct.unpack(">Q", data[secs[".reginfo"][4] + 8: secs[".reginfo"][4] + 16])[0]
    else:
        # derive GP from the function prologue:
        #   lui $gp, hi ; daddu $gp, $gp, $t9 ; daddiu $gp, $gp, lo   ($t9 = function entry)
        pre = capstone.Cs(CS_ARCH_MIPS, CS_MODE_MIPS64 | CS_MODE_BIG_ENDIAN)
        hi = lo = None
        for ins in pre.disasm(data[off: off + 64], start):
            o = [x.strip() for x in ins.op_str.split(",")]
            if ins.mnemonic == "lui" and o[0] == "$gp":
                hi = int(o[1], 0)
            elif ins.mnemonic == "daddiu" and len(o) == 3 and o[0] == "$gp" and o[1] == "$gp" and lo is None and hi is not None:
                lo = int(o[2], 0)
                break
        if hi is None or lo is None:
            sys.exit("cannot derive $gp; pass --gp")
        gp = ((hi << 16) + start + lo) & 0xFFFFFFFFFFFFFFFF
    ro = secs[".rodata"]
    ro0, ro1 = ro[3], ro[3] + ro[5]
    sys.stderr.write("$gp = 0x%x\n" % gp)

    def describe(va):
        if va in fsyms:
            return "fn %s" % fsyms[va]
        if ro0 <= va < ro1:
            o = v2o(segs, va)
            s = data[o: data.find(b"\0", o)]
            if s and all(0x20 <= c < 0x7F for c in s[:70]):
                return "str %r" % s[:70].decode("latin-1")
        return "0x%x" % va

    off = v2o(segs, start)
    code = data[off: off + (end - start)]
    md = capstone.Cs(CS_ARCH_MIPS, CS_MODE_MIPS64 | CS_MODE_BIG_ENDIAN)
    regs = {}
    for ins in md.disasm(code, start):
        line = "0x%011x: %s  %-8s %s" % (ins.address, ins.bytes.hex(), ins.mnemonic, ins.op_str)
        ops = [x.strip() for x in ins.op_str.split(",")]
        note = ""
        m = ins.mnemonic
        try:
            if m == "lui" and len(ops) == 2:
                regs[ops[0]] = int(ops[1], 0) << 16
            elif m in ("daddiu", "addiu") and len(ops) == 3 and ops[0] == ops[1] and ops[1] in regs:
                if m == "addiu":
                    regs.pop(ops[1], None)
                else:
                    lo = int(ops[2], 0)
                    va = (regs[ops[1]] + lo) & 0xFFFFFFFFFFFFFFFF
                    d = describe(va)
                    note = "  ; $%s = %s" % (ops[0].lstrip("$"), d)
                    regs.pop(ops[1], None)
            elif m == "ld" and len(ops) == 2 and ops[1].endswith("($gp)"):
                slot = gp + int(ops[1].replace("($gp)", ""), 0)
                val = struct.unpack(">Q", data[v2o(segs, slot): v2o(segs, slot) + 8])[0]
                regs[ops[0]] = val
                note = "  ; $%s = GOT[0x%x] = %s" % (ops[0].lstrip("$"), slot, describe(val))
            elif m == "jalr":
                r = ins.op_str
                if r in regs:
                    note = "  ; call %s" % describe(regs[r])
            elif m == "jal":
                note = "  ; call %s" % describe(int(ins.op_str, 16))
        except (ValueError, KeyError):
            pass
        print(line + note)
    if "--strings" in sys.argv:
        print("\n-- printable strings in range --")
        i = off
        end_off = off + (end - start)
        while i < end_off:
            if 0x20 <= data[i] < 0x7F:
                j = i
                while j < end_off and 0x20 <= data[j] < 0x7F:
                    j += 1
                if j - i >= 2:
                    print("0x%011x: %r" % (start + (i - off), data[i:j].decode("latin-1")))
                i = j
            else:
                i += 1


if __name__ == "__main__":
    main()
