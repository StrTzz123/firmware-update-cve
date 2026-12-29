#!/usr/bin/env python3
"""B05-08 - annotate a Thumb function of an ARM ELF (vendor binaries are ET_EXEC, base 0x10000).

  python3 -I disasm.py <elf> <symbol|0xADDR> [max_bytes]

Prints `addr:  bytes  instruction` and, for PC-relative literal loads, the literal value and the
C string it points at (rodata). Needs capstone (iotverify conda env) and nm for symbol sizes.
"""
import subprocess
import sys
from pathlib import Path

import capstone
from capstone import arm

BASE = 0x10000


def cstr(blob, off, n=110):
    end = blob.find(b"\0", off)
    if end < 0 or end - off > n:
        return None
    s = blob[off:end]
    if not s or any(b < 0x20 or b > 0x7E for b in s):
        return None
    return s.decode("ascii")


def main():
    elf = Path(sys.argv[1])
    target = sys.argv[2]
    blob = elf.read_bytes()
    if target.startswith("0x"):
        start, size = int(target, 16), int(sys.argv[3], 16)
    else:
        out = subprocess.run(["nm", "-S", str(elf)], capture_output=True, text=True).stdout
        hit = [ln.split() for ln in out.splitlines() if ln.split()[-1] == target]
        if not hit:
            sys.exit(f"symbol {target} not found")
        start, size = (int(hit[0][0], 16) & ~1), int(hit[0][1], 16)
        if len(sys.argv) > 3:
            size = int(sys.argv[3], 16)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    md.detail = True
    md.skipdata = True
    code = blob[start - BASE:start - BASE + size]
    lit = {}
    for ins in md.disasm(code, start):
        note = ""
        if ins.id == arm.ARM_INS_LDR and ins.operands[1].type == arm.ARM_OP_MEM \
                and ins.operands[1].mem.base == arm.ARM_REG_PC:
            pcv = (ins.address + 4) & ~3
            addr = pcv + ins.operands[1].mem.disp
            off = addr - BASE
            if 0 <= off <= len(blob) - 4:
                val = int.from_bytes(blob[off:off + 4], "little")
                lit[ins.operands[0].reg] = val
                note = f"  ; [{addr:#x}] = {val:#x}"
                if 0 < val - BASE < len(blob):
                    s = cstr(blob, val - BASE)
                    if s:
                        note += f' -> "{s}"'
        elif ins.id in (arm.ARM_INS_ADD, arm.ARM_INS_SUB) and len(ins.operands) == 3 \
                and ins.operands[2].type == arm.ARM_OP_IMM and ins.operands[1].reg in lit:
            val = lit[ins.operands[1].reg] + (ins.operands[2].imm if ins.id == arm.ARM_INS_ADD else -ins.operands[2].imm)
            lit[ins.operands[0].reg] = val
            note = f"  ; {val:#x}"
            if 0 < val - BASE < len(blob):
                s = cstr(blob, val - BASE)
                if s:
                    note += f' -> "{s}"'
        if ins.mnemonic.startswith("bl") and ins.operands and ins.operands[0].type == arm.ARM_OP_IMM:
            tgt = ins.operands[0].imm
            nm = subprocess.run(["nm", str(elf)], capture_output=True, text=True).stdout
            for ln in nm.splitlines():
                p = ln.split()
                if len(p) == 3 and (int(p[0], 16) & ~1) == tgt:
                    note += f"  ; <{p[2]}>"
                    break
        print(f"{ins.address:08x}: {ins.bytes.hex():<10} {ins.mnemonic:<8} {ins.op_str}{note}")


if __name__ == "__main__":
    main()
