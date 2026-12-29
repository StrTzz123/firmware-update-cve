#!/usr/bin/env python3
"""B11-01 -- annotated MIPS32 disassembly of a stripped Ruijie shared object.

    python3 -I dis_annot.py <elf> <start_hex> <stop_hex>

Resolves every `lw $r, N($gp)` GOT load: a slot that points into .rodata is
shown as the C string it references, a slot that goes through a lazy .MIPS.stubs
entry is shown as the dynamic symbol it binds to.  Offsets are image offsets ==
virtual addresses for the R/E segment of libupgrade.so.1.1.
"""
import struct, sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

def cstr(data, off, n=70):
    e = data.find(b"\0", off)
    s = data[off:min(e, off + n)]
    return s.decode("latin1").replace("\n", "\\n").replace("\t", "\\t")

def main():
    path, start, stop = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    f = open(path, "rb"); elf = ELFFile(f)
    seg = [s for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
    def read(addr, n):
        for s in seg:
            if s["p_vaddr"] <= addr < s["p_vaddr"] + s["p_filesz"]:
                f.seek(s["p_offset"] + addr - s["p_vaddr"]); return f.read(n)
        return b""
    got = elf.get_section_by_name(".got")
    gp = got["sh_addr"] + 0x7ff0
    dynsym = elf.get_section_by_name(".dynsym")
    syms = list(dynsym.iter_symbols())
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    code = read(start, stop - start)
    text = list(md.disasm(code, start))
    for i, ins in enumerate(text):
        note = ""
        op = ins.op_str.replace("\t", " ").strip()
        if ins.mnemonic == "lw" and "($gp)" in op:
            try:
                off = int(op.split("($gp)")[0].split(",")[-1].strip(), 0)
                slot = gp + off
                val = struct.unpack("<I", read(slot, 4))[0]
                stubs = elf.get_section_by_name(".MIPS.stubs")
                ro = elf.get_section_by_name(".rodata")
                if stubs and stubs["sh_addr"] <= val < stubs["sh_addr"] + stubs["sh_size"]:
                    base = val & ~0xf
                    raw = read(base, 16)
                    # o32 16-byte lazy stub: lw t9,N(gp); move gp,ra; jalr t9; addiu t8,zero,<symidx>
                    symidx = struct.unpack("<I", raw[12:16])[0] & 0xffff
                    name = syms[symidx].name if symidx < len(syms) else "?"
                    note = "   ; GOT[0x%x] -> lazy stub 0x%x => %s" % (slot, val, name)
                elif ro and ro["sh_addr"] <= val < ro["sh_addr"] + ro["sh_size"]:
                    note = "   ; GOT[0x%x] -> rodata 0x%x (%s...)" % (slot, val, cstr(read(val, 80), 0, 40))
                else:
                    note = "   ; GOT[0x%x] -> 0x%x" % (slot, val)
            except Exception as ex:
                note = "   ; ? %s" % ex
        print("%8x:  %-8s %-34s%s" % (ins.address, ins.mnemonic, op, note))
        # data words in the stream (stub data pairs / pool) are not decoded by capstone; ignore

if __name__ == "__main__":
    main()
