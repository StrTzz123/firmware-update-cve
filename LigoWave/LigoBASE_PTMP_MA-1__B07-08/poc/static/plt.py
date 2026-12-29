"""Resolve ARM PLT stubs of an ELF to imported symbol names.

    python -I plt.py utilbox            -> "stub_va symbol" lines
    python -I plt.py utilbox 0xb830     -> symbol for one stub
"""
import struct
import sys

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM
from capstone.arm import ARM_OP_IMM, ARM_OP_MEM, ARM_OP_REG, ARM_REG_IP, ARM_REG_PC
from elftools.elf.elffile import ELFFile


def resolve(path):
    elf = ELFFile(open(path, "rb"))
    rel = None
    for sec in elf.iter_sections():
        if sec.header["sh_type"] == "SHT_REL" and sec.name == ".rel.plt":
            rel = sec
    dynsym = elf.get_section_by_name(".dynsym")
    plt = elf.get_section_by_name(".plt")
    got_map = {r["r_offset"]: dynsym.get_symbol(r["r_info_sym"]).name for r in rel.iter_relocations()}
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM)
    md.detail = True
    out = {}
    code = plt.data()
    base = plt.header["sh_addr"]
    # first entry is the resolver (20 bytes), then 12-byte stubs
    va = base + 20
    while va < base + len(code):
        ins = list(md.disasm(code[va - base:va - base + 12], va))
        got = None
        ip = None
        for i in ins:
            o = i.operands
            if i.mnemonic == "add" and o[1].type == ARM_OP_REG and o[1].reg == ARM_REG_PC and o[2].type == ARM_OP_IMM:
                ip = (i.address + 8) + o[2].imm
            elif i.mnemonic == "add" and o[1].type == ARM_OP_REG and o[1].reg == ARM_REG_IP and o[2].type == ARM_OP_IMM and ip is not None:
                ip += o[2].imm
            elif i.mnemonic.startswith("ldr") and o[1].type == ARM_OP_MEM and o[1].mem.base == ARM_REG_IP:
                got = ip + o[1].mem.disp
        if got in got_map:
            out[va] = got_map[got]
        va += 12
    return out


if __name__ == "__main__":
    m = resolve(sys.argv[1])
    if len(sys.argv) > 2:
        a = int(sys.argv[2], 0)
        print(m.get(a, "?"))
    else:
        for a, n in sorted(m.items()):
            print(f"0x{a:x} {n}")
