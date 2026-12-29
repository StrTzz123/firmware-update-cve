#!/usr/bin/env python3
"""Annotated disassembly for the GS1900-10HP (MIPS32 BE, uClibc) binaries.

`llvm-objdump -d` cannot name the targets of the gp-relative GOT loads through which MIPS
PIC code calls imported functions or loads string literals. This wrapper adds, as a
trailing comment, what `lw $rN, off($gp)` really loads:
  - a dynamic relocation at that GOT address  -> reloc type + symbol name
  - a link-time constant in the GOT           -> the string (or value) it points to
Branch targets are annotated with the enclosing function.

Usage:  mips_annot.py <elf> <start_hex> <stop_hex>
Needs pyelftools (use ~/.conda/envs/iotverify/bin/python -I).
"""
import bisect
import re
import struct
import subprocess
import sys

from elftools.elf.elffile import ELFFile

R_MIPS = {0: "NONE", 2: "32", 3: "REL32", 4: "26", 5: "HI16", 6: "LO16", 7: "GPREL16", 9: "GOT16",
          11: "CALL16", 12: "GPREL32"}


def main():
    path, start, stop = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    raw = open(path, "rb").read()
    with open(path, "rb") as fh:
        elf = ELFFile(fh)
        loads = [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in elf.iter_segments()
                 if s["p_type"] == "PT_LOAD"]

        def off_of(va):
            for v, o, sz in loads:
                if v <= va < v + sz:
                    return va - v + o
            return None

        def word(va):
            o = off_of(va)
            return struct.unpack(">I", raw[o:o + 4])[0] if o is not None else None

        def cstr(va):
            o = off_of(va)
            if o is None:
                return None
            end = raw.find(b"\0", o)
            s = raw[o:end]
            if 0 < len(s) <= 160 and all(32 <= c < 127 or c in (9, 10) for c in s):
                return s.decode()
            return None

        gp = 0
        reg = elf.get_section_by_name(".reginfo")
        if reg is not None:
            gp = struct.unpack(">I", reg.data()[20:24])[0]
        funcs = {}
        relocs = {}
        # Lazy binding: a GOT slot that has no dynamic relocation still holds the address of
        # its .plt stub, and .dynsym lists every imported function at that stub address.
        plt_names = {}
        for s in elf.get_section_by_name(".dynsym").iter_symbols():
            if s["st_info"]["type"] == "STT_FUNC" and s["st_value"]:
                plt_names.setdefault(s["st_value"], s.name)
        for sec in elf.iter_sections():
            if sec["sh_type"] == "SHT_REL":
                symtab = elf.get_section(sec["sh_link"])
                for r in sec.iter_relocations():
                    sym = symtab.get_symbol(r["r_info_sym"]) if r["r_info_sym"] else None
                    relocs[r["r_offset"]] = (R_MIPS.get(r["r_info_type"], str(r["r_info_type"])),
                                             sym.name if sym else "")
            if sec["sh_type"] == "SHT_SYMTAB" and sec.name != ".dynsym":
                for s in sec.iter_symbols():
                    if s["st_info"]["type"] == "STT_FUNC" and s["st_value"] and s.name:
                        funcs.setdefault(s["st_value"], s.name)
    faddrs = sorted(funcs)

    def func_at(va):
        i = bisect.bisect_right(faddrs, va) - 1
        return funcs[faddrs[i]] if i >= 0 else None

    out = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", "--start-address=0x%x" % start,
                          "--stop-address=0x%x" % stop, path], capture_output=True, text=True).stdout
    gvals = {}                       # register -> GOT slot address loaded through $gp
    clear_now = False
    for line in out.splitlines():
        m = re.match(r"^\s+([0-9a-f]+):\s+(\S+)\s*(.*?)\s*(<[^>]*>)?\s*$", line)
        if not m:
            if line.endswith(">:") and start <= int(line.split()[0], 16) < stop:
                print(line)
            continue
        addr, insn, ops = int(m.group(1), 16), m.group(2), m.group(3).strip()
        note = ""
        gm = re.match(r"^\$(\w+), (-?0x[0-9a-f]+)\(\$(\w+)\)$", ops)
        if gm and gm.group(3) == "gp" and gp:
            reg, gaddr = gm.group(1), gp + int(gm.group(2), 16)
            gvals[reg] = gaddr
            if gaddr in relocs:
                note = "GOT 0x%x: R_MIPS_%s %s" % (gaddr, relocs[gaddr][0], relocs[gaddr][1])
            else:
                val = word(gaddr)
                # lazy binding: the slot still holds the address of the .plt stub, and .dynsym
                # lists every imported function at that stub address. Only a load into $t9
                # (the MIPS call register) is a call; other values are data-pool page bases.
                if val in plt_names and reg in ("25", "t9"):
                    note = "GOT 0x%x -> %s (imported)" % (gaddr, plt_names[val])
                elif val is not None:
                    note = "GOT 0x%x -> 0x%x" % (gaddr, val)
        else:
            # string literal: lw $aN, off($gp) ; addiu $aX, $aN, imm  ->  *(GOT slot) + imm
            am = re.match(r"^\$(\w+), \$(\w+), (-?0x[0-9a-f]+)$", ops)
            if am and insn == "addiu" and gvals.get(am.group(2)) is not None and gvals[am.group(2)] not in relocs:
                val = word(gvals[am.group(2)])
                if val:
                    target = (val + int(am.group(3), 16)) & 0xFFFFFFFF
                    sval = cstr(target)
                    note = '=> "%s"' % sval if sval is not None else "=> 0x%x" % target
            wm = re.match(r"^\$(\w+)", ops)
            if wm:
                gvals.pop(wm.group(1), None)
        if clear_now:                # (the instruction after jal/jalr was its delay slot)
            gvals.clear()             # caller-saved registers do not survive a call
        clear_now = insn in ("jalr", "jal")
        tm = re.search(r"(?<![\w$])0x([0-9a-f]+)$", ops)
        if tm and (insn in ("j", "jal", "b", "bal") or re.match(r"^b[a-z]+z?$", insn)):
            fn = func_at(int(tm.group(1), 16))
            if fn:
                note = (note + "  | " if note else "") + "-> %s+0x%x" % (fn, int(tm.group(1), 16) - faddrs[bisect.bisect_right(faddrs, int(tm.group(1), 16)) - 1])
        print("%6x:  %-7s %-36s%s" % (addr, insn, ops, (" ; " + note) if note else ""))


if __name__ == "__main__":
    main()
