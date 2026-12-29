#!/usr/bin/env python3
"""B05-08 - xref + annotated disassembly for the stripped Thumb-2 binary /customer/upgrade.

  python3 -I xref.py <elf> str  <0xSTR_VADDR>...        # which function references these strings
  python3 -I xref.py <elf> dis  <0xFUNC_START> [bytes]  # annotated listing of one function

Function starts are inferred from `push {..., lr}` prologues; string references are PC-relative
literal pools (`ldr rX,[pc,#imm]` + optional `add rX, pc`). ET_EXEC image base is 0x10000.
"""
import bisect
import subprocess
import sys
from pathlib import Path

import capstone
from capstone import arm

BASE = 0x10000


def load(elf):
    blob = Path(elf).read_bytes()
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_THUMB)
    md.detail = True
    md.skipdata = True
    end = 0x41C14 if "upgrade" in str(elf) else 0x35B04
    listing = list(md.disasm(blob[:end], BASE))
    rel = subprocess.run(["readelf", "-rW", str(elf)], capture_output=True, text=True).stdout
    plt = {}
    for ln in rel.splitlines():
        p = ln.split()
        if len(p) >= 5 and p[2] == "R_ARM_JUMP_SLOT":
            plt[int(p[0], 16)] = p[4].split("@")[0].lstrip("_")
    # literal-pool consumers: addr of `ldr rX,[pc,#imm]` -> (literal va, reg)
    lit_use = []
    for i in listing:
        if i.id == arm.ARM_INS_LDR and i.operands[1].type == arm.ARM_OP_MEM \
                and i.operands[1].mem.base == arm.ARM_REG_PC:
            pcv = (i.address + 4) & ~3
            lit_use.append((i.address, pcv + i.operands[1].mem.disp, i.operands[0].reg))
    starts = sorted({i.address for i in listing if i.id == arm.ARM_INS_PUSH and i.mnemonic == "push"
                     and i.operands[-1].type == arm.ARM_OP_REG
                     and i.operands[-1].reg == arm.ARM_REG_LR})
    return dict(blob=blob, listing=listing, plt=plt, lit_use=lit_use, starts=starts)


def word(d, va):
    off = va - BASE
    if 0 <= off <= len(d["blob"]) - 4:
        return int.from_bytes(d["blob"][off:off + 4], "little")
    return None


def cstr(d, va, n=100):
    w = word(d, va)
    off = va - BASE
    if w is not None and 0 < w - BASE < len(d["blob"]):
        va = w
        off = va - BASE
    if not 0 <= off < len(d["blob"]):
        return None
    e = d["blob"].find(b"\0", off)
    if e < 0 or e - off > n:
        return None
    s = d["blob"][off:e]
    if not s or any(c < 0x20 or c > 0x7E for c in s):
        return None
    return s.decode("ascii")


def func_of(d, addr):
    i = bisect.bisect_right(d["starts"], addr) - 1
    return d["starts"][i] if i >= 0 else BASE


def resolve(d, use_addr, lit_va, reg):
    """Return (target va, kind) for a literal load followed by an optional `add reg, pc`."""
    val = word(d, lit_va)
    if val is None:
        return None
    for i in d["listing"]:
        if i.address <= use_addr:
            continue
        if i.address > use_addr + 6:
            break
        if i.id == arm.ARM_INS_ADD and len(i.operands) == 2 and i.operands[0].reg == reg \
                and i.operands[1].type == arm.ARM_OP_REG and i.operands[1].reg == arm.ARM_REG_PC:
            return (val + i.address + 4) & 0xFFFFFFFF
        if i.id == arm.ARM_INS_ADD and len(i.operands) == 3 and i.operands[0].reg == reg \
                and i.operands[1].reg == reg and i.operands[2].type == arm.ARM_OP_REG \
                and i.operands[2].reg == arm.ARM_REG_PC:
            return (val + i.address + 4) & 0xFFFFFFFF
    return val


def main():
    elf = sys.argv[1]
    d = load(elf)
    if sys.argv[2] == "str":
        want = {int(a, 16) for a in sys.argv[3:]}
        seen = set()
        for use_addr, lit_va, reg in d["lit_use"]:
            tgt = resolve(d, use_addr, lit_va, reg)
            if tgt in want:
                f = func_of(d, use_addr)
                key = (tgt, f)
                if key not in seen:
                    seen.add(key)
                    print(f"{tgt:#x} {cstr(d, tgt)!r:40} <- ldr@{use_addr:#x} in function {f:#x}")
    elif sys.argv[2] == "dis":
        start = int(sys.argv[3], 16)
        size = int(sys.argv[4], 16) if len(sys.argv) > 4 else 0x200
        plt_rev = {}
        for slot, name in d["plt"].items():
            plt_rev[(slot - 0x61ef8 if "upgrade" in elf else slot - 0x55f00)] = name
        lit_by_use = {u: (l, r) for u, l, r in d["lit_use"]}
        for i in d["listing"]:
            if i.address < start or i.address >= start + size:
                continue
            note = ""
            if i.address in lit_by_use:
                lit_va, reg = lit_by_use[i.address]
                tgt = resolve(d, i.address, lit_va, reg)
                if tgt is not None:
                    note = f"  ; ={tgt:#x}"
                    s = cstr(d, tgt)
                    if s:
                        note += f' -> "{s}"'
            if i.mnemonic in ("bl", "blx", "b", "b.w") and i.operands and i.operands[0].type == arm.ARM_OP_IMM:
                t = i.operands[0].imm
                if t in plt_rev:
                    note += f"  ; <{plt_rev[t]}>"
                else:
                    note += f"  ; <sub_{t:x}>"
            print(f"{i.address:08x}: {i.bytes.hex():<10} {i.mnemonic:<8} {i.op_str}{note}")


if __name__ == "__main__":
    main()
