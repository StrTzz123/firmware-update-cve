#!/usr/bin/env python3
"""B11-01 -- linear call graph of one function in a stripped Ruijie MIPS32 ELF.

    python3 -I callgraph.py <elf> <start_hex> <end_hex> [more start:end pairs...]

Prints, in address order, every internal `jal/bal` target (resolved to the
exported symbol that contains it), every external call through the GOT
(.MIPS.stubs lazy binding), every `rodata` string reference and the branch
instructions.  Used to confirm who calls rpmReadPackageFile / system().
"""
import re, struct, sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

def main():
    path = sys.argv[1]; f = open(path, "rb"); elf = ELFFile(f)
    segs = [s for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
    def read(addr, n):
        for s in segs:
            if s["p_vaddr"] <= addr < s["p_vaddr"] + s["p_filesz"]:
                f.seek(s["p_offset"] + addr - s["p_vaddr"]); return f.read(n)
        return b""
    got = elf.get_section_by_name(".got"); gp = got["sh_addr"] + 0x7ff0
    ds = elf.get_section_by_name(".dynsym"); syms = list(ds.iter_symbols())
    exp = sorted((s["st_value"], s.name) for s in syms if s["st_shndx"] != "SHN_UNDEF" and s["st_value"])
    def owner(a):
        o = "sub_%x" % a
        for v, n in exp:
            if v <= a: o = "%s+0x%x" % (n, a - v) if a != v else n
        return o
    st = elf.get_section_by_name(".MIPS.stubs")
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    bases = {}            # reg -> rodata base value
    GPREL = re.compile(r"\$(\w+), (-?0x[0-9a-f]+|-?\d+)\(\$gp\)")
    def gotslot(off):
        addr = gp + off
        raw = read(addr, 4)
        if len(raw) < 4: return None
        return struct.unpack("<I", raw)[0]
    relocs = {}         # GOT slot -> symbol (executables use .plt + R_MIPS_JUMP_SLOT)
    for sn in (".rel.dyn", ".rel.plt"):
        sec = elf.get_section_by_name(sn)
        if sec is not None:
            for r in sec.iter_relocations():
                nm = syms[r["r_info_sym"]].name if r["r_info_sym"] else ""
                relocs[r["r_offset"]] = nm
    plt = elf.get_section_by_name(".plt"); pltrel = elf.get_section_by_name(".rel.plt")
    def pltsym(a):
        # non-PIC MIPS PLT entry (16 bytes): lui $t7,hi ; lw $t9,lo($t7) ; jr $t9 ; addiu $t8,$t7,lo
        if plt is None or not (plt["sh_addr"] + 32 <= a < plt["sh_addr"] + plt["sh_size"]):
            return None
        ins = list(md.disasm(read(a, 12), a))
        if len(ins) < 3 or ins[0].mnemonic != "lui" or ins[1].mnemonic != "lw":
            return None
        hi = int(ins[0].op_str.split(", ")[1], 0) << 16
        lo = int(ins[1].op_str.split(", ")[1].split("(")[0], 0)
        return relocs.get(hi + lo) or None
    def symof(val):
        if st and st["sh_addr"] <= val < st["sh_addr"] + st["sh_size"]:
            return syms[struct.unpack("<I", read(val + 12, 4))[0] & 0xffff].name
        return None
    def cstr(a):
        raw = read(a, 90); e = raw.find(b"\0")
        if e < 0: return None
        s = raw[:e]
        if not s or any(c < 9 or c > 126 for c in s): return None
        return s.decode("latin1").replace("\n", "\\n")
    pending = {}          # reg -> (address, symbol)
    for rng in sys.argv[2:]:
        a, b = [int(x, 16) for x in rng.split(":")]
        bases.clear(); pending.clear()
        print("=== %s  [0x%x..0x%x)  (%s)" % (path.rsplit("/", 1)[-1], a, b, owner(a)))
        for ins in md.disasm(read(a, b - a), a):
            op = ins.op_str.replace("\t", " ").strip(); note = ""
            m = GPREL.match(op)
            parts = [p.strip() for p in op.split(",")]
            dst = parts[0] if len(parts) > 1 else None
            if ins.mnemonic == "lw" and m:
                slotaddr = gp + int(m.group(2), 0)
                val = gotslot(int(m.group(2), 0))
                if slotaddr in relocs and relocs[slotaddr]:
                    pending["$" + m.group(1)] = (ins.address, relocs[slotaddr]); note = "=> %s" % relocs[slotaddr]
                elif val is not None:
                    s = symof(val)
                    if s: pending["$" + m.group(1)] = (ins.address, s); note = "=> %s" % s
                    else:
                        c = cstr(val)
                        if c is not None and len(c) >= 3: note = '-> "%s"' % c
                        else: bases[m.group(1)] = val; note = "= base 0x%x" % val
            elif ins.mnemonic in ("addiu", "ori", "addu") and dst in bases and len(parts) == 3:
                src = parts[1]
                if src in bases:
                    try:
                        imm = int(parts[2], 0)
                        c = cstr(bases[src] + imm)
                        if c is not None: note = '-> 0x%x "%s"' % (bases[src] + imm, c)
                    except ValueError: pass
                else:
                    bases.pop(dst, None)
            elif ins.mnemonic == "move" and dst in bases:
                if parts[1] in bases: bases[dst] = bases[parts[1]]
                else: bases.pop(dst, None)
            elif dst and ins.mnemonic not in ("sw", "beq", "bne", "beqz", "bnez", "lui", "nop", "jalr", "jr", "bgez", "blez", "bgtz", "bltz", "bal", "b") \
                    and not ins.mnemonic.startswith("l") and not ins.mnemonic.startswith("s") and dst in bases:
                bases.pop(dst, None)
            if ins.mnemonic == "jalr" and op in pending:
                note = "CALL %s" % pending[op][1]
            if ins.mnemonic in ("jal", "bal") and op.startswith("0x"):
                ps = pltsym(int(op, 16))
                note = ("CALL %s" % ps) if ps else "-> %s" % owner(int(op, 16))
            if note or ins.mnemonic in ("beq", "bne", "beqz", "bnez", "bgez", "bltz", "bgtz", "blez", "b", "bal", "jal", "jr", "jalr", "li", "lui"):
                print("%6x:  %-7s %-36s %s" % (ins.address, ins.mnemonic, op, note))

if __name__ == "__main__":
    main()
