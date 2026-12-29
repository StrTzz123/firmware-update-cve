#!/usr/bin/env python3
"""Thumb-2 / ARM disassembly helper for the stripped BAS-IP binaries.

usage:
  python3 -I elf_thumb_disasm.py <elf> <start_hex> <end_hex> [arm|thumb]
  python3 -I elf_thumb_disasm.py <elf> all            # whole .text, Thumb

Function boundaries come from .ARM.exidx (still present in the stripped
binaries). pc-relative literal loads are annotated with the literal value and,
when it is a pointer to a read-only string, with that string; `add rX, pc`
(PC-relative address materialisation) is resolved the same way. PLT stubs
(Thumb and ARM flavour) are resolved to imported symbol names.
"""
import struct, sys
from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from capstone import arm as A
from elftools.elf.elffile import ELFFile


class Image:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        self.elf = ELFFile(open(path, "rb"))
        self.segs = [(s["p_vaddr"], s["p_filesz"], s["p_offset"]) for s in self.elf.iter_segments()
                     if s["p_type"] == "PT_LOAD"]
        self.plt = {}
        self.funcs = []
        self._plt()
        self._exidx()

    def read(self, va, n):
        for v, sz, off in self.segs:
            if v <= va < v + sz:
                return self.data[off + va - v: off + va - v + n]
        return b""

    def _plt(self):
        rel = self.elf.get_section_by_name(".rel.plt")
        dynsym = self.elf.get_section_by_name(".dynsym")
        got = {}
        if rel and dynsym:
            for r in rel.iter_relocations():
                got[r["r_offset"]] = dynsym.get_symbol(r["r_info_sym"]).name
        self.plt.update(got)
        # ARM-mode stubs: add ip,pc,#a; add ip,ip,#b; ldr pc,[ip,#c]!
        text = self.elf.get_section_by_name(".text")["sh_addr"]
        for addr in range(0x2400, text, 12):
            w = self.read(addr, 12)
            if len(w) < 12:
                break
            i0, i1, i2 = struct.unpack("<III", w)
            if (i0 & 0xFFFFF000) == 0xE28FC000 and (i1 & 0xFFFFF000) == 0xE28CC000 \
                    and (i2 & 0xFFFFF000) == 0xE5BCF000:
                g = addr + 8 + (i0 & 0xFFF) + (i1 & 0xFFF) + (i2 & 0xFFF)
                if g in got:
                    self.plt[addr] = got[g]

    def _exidx(self):
        sec = self.elf.get_section_by_name(".ARM.exidx")
        if not sec:
            return
        raw = sec.data()
        base = sec["sh_addr"]
        for i in range(0, len(raw), 8):
            word = struct.unpack_from("<I", raw, i)[0]
            off = ((word & 0x7FFFFFFF) ^ 0x40000000) - 0x40000000   # PREL31
            self.funcs.append((base + i + off) & ~1)

    def cstr(self, va, maxlen=90):
        b = self.read(va, maxlen)
        if not b:
            return None
        b = b.split(b"\0")[0]
        if 2 <= len(b) and all(32 <= c < 127 or c in (9, 10, 13) for c in b):
            return b.decode()
        return None

    def sym(self, va):
        if va in self.plt:
            return self.plt[va]
        if (va & ~1) in self.plt:
            return self.plt[va & ~1]
        return None


def disasm(img, start, end, mode):
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM if mode == "arm" else CS_MODE_THUMB)
    md.detail = True
    code = img.read(start, end - start)
    pend = {}       # reg -> literal value loaded from [pc,#imm]
    literals = set()
    addr = start
    step = 4 if mode == "arm" else 2
    in_pool = False
    while addr < end:
        if addr in literals:
            in_pool = True
        if in_pool:
            w = img.read(addr, 4)
            s4 = img.cstr(addr, 60)
            if s4 is not None and len(s4) >= 4 and addr + len(s4) <= end:
                print(f"{addr:#7x}: {img.read(addr, len(s4) + 1).hex():<10} .asciz   {s4!r}")
                addr += len(s4) + 1
                continue
            print(f"{addr:#7x}: {w.hex():<10} .word    {struct.unpack('<I', w)[0]:#x}")
            addr += 4
            continue
        got = list(md.disasm(code[addr - start: addr - start + 4], addr, count=1))
        if not got:
            addr += step
            continue
        ins = got[0]
        ops = ins.operands
        note = ""
        pc = (ins.address + 4) & ~3
        if mode == "thumb" and ins.id == A.ARM_INS_LDR and len(ops) == 2 \
                and ops[1].type == A.ARM_OP_MEM and ops[1].mem.base == A.ARM_REG_PC \
                and ops[0].type == A.ARM_OP_REG:
            lit = pc + ops[1].mem.disp
            literals.add(lit)
            raw = img.read(lit, 4)
            if len(raw) == 4:
                val = struct.unpack("<I", raw)[0]
                pend[ops[0].reg] = val
                note = f"; [{lit:#x}] = {val:#x}"
                s = img.cstr(val)
                if s is not None:
                    note += f' -> "{s}"'
                if val in img.plt:
                    note += f" (GOT {img.plt[val]})"
        elif mode == "thumb" and ins.id == A.ARM_INS_ADD and ops \
                and ops[0].type == A.ARM_OP_REG and ops[-1].type == A.ARM_OP_REG \
                and ops[-1].reg == A.ARM_REG_PC and ops[0].reg in pend:
            val = (pend[ops[0].reg] + ins.address + 4) & 0xFFFFFFFF   # ADD Rd,PC: no alignment
            note = f"; {ins.reg_name(ops[0].reg)} = {val:#x}"
            s = img.cstr(val)
            if s is not None:
                note += f' -> "{s}"'
        elif ins.id in (A.ARM_INS_BL, A.ARM_INS_BLX) and ops and ops[0].type == A.ARM_OP_IMM:
            s = img.sym(ops[0].imm)
            if s:
                note = f"; -> {s}"
            elif ins.id == A.ARM_INS_BLX and mode == "thumb":
                note = f"; -> ARM {ops[0].imm:#x}"
        elif mode == "thumb" and ins.id == A.ARM_INS_ADR and len(ops) == 2 \
                and ops[1].type == A.ARM_OP_IMM:
            val = (pc + ops[1].imm) & 0xFFFFFFFF
            pend[ops[0].reg] = (val - pc) & 0xFFFFFFFF
            note = f"; {ins.reg_name(ops[0].reg)} = {val:#x}"
            s2 = img.cstr(val)
            if s2 is not None:
                note += f' -> "{s2}"'
        print(f"{ins.address:#7x}: {ins.bytes.hex():<10} {ins.mnemonic:<8} {ins.op_str}"
              f"{'  ' if note else ''}{note}")
        addr += ins.size
    return


def main():
    img = Image(sys.argv[1])
    mode = sys.argv[4] if len(sys.argv) > 4 else "thumb"
    if sys.argv[2] == "all":
        text = img.elf.get_section_by_name(".text")["sh_addr"]
        starts = sorted(set(img.funcs) | {text})
        for i, s in enumerate(starts):
            e = starts[i + 1] if i + 1 < len(starts) else img.segs[0][0] + img.segs[0][1]
            print(f"\n==== func {s:#x} ({e - s} bytes) ====")
            disasm(img, s, e, "thumb")
        return
    disasm(img, int(sys.argv[2], 16), int(sys.argv[3], 16), mode)


if __name__ == "__main__":
    main()
