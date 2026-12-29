#!/usr/bin/env python3
"""Annotated MIPS32 big-endian disassembly for the B11-22 vendor binaries (standard library + capstone).

The objdump on the server has no MIPS backend and pyelftools cannot look up sections in these files, so the
dynamic symbol table and the GOT relocations are parsed from PT_DYNAMIC directly. `lw $t9, off($gp)` call
slots are resolved to real symbol names and lui/addiu string references are annotated.

usage: mipsdis.py <elf> <func_name | 0xVA> [max_bytes] [stop_va]
"""
import struct
import sys

import capstone

md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_BIG_ENDIAN)
DT = dict(HASH=4, STRTAB=5, SYMTAB=6, RELA=7, RELASZ=8, STRSZ=10, SYMENT=11, REL=17, RELSZ=18,
          PLTREL=20, JMPREL=23, PLTRELSZ=2, GNU_HASH=0x6ffffef5)


class Elf:
    """Minimal ELF32 big-endian reader: symbols, function sizes, GOT relocation map."""

    def __init__(self, path):
        self.b = open(path, "rb").read()
        b = self.b
        phoff = struct.unpack_from(">I", b, 28)[0]
        phentsize, phnum = struct.unpack_from(">HH", b, 42)
        self.segs, dyn = [], None
        for n in range(phnum):
            p_type, p_offset, p_vaddr, _, p_filesz = struct.unpack_from(">5I", b, phoff + n * phentsize)
            if p_type == 1:
                self.segs.append((p_vaddr, p_offset, p_filesz))
            elif p_type == 2:
                dyn = (p_offset, p_filesz)
        d, o = {}, dyn[0]
        while True:
            tag, val = struct.unpack_from(">iI", b, o)
            if tag == 0:
                break
            d.setdefault(tag, val)
            o += 8
        self.d = d
        symtab = self.off(d[DT["SYMTAB"]])
        self.syms, self.funcsize, self.undef = {}, {}, {}
        for n in range(self.nsym(d)):
            st_name, st_value, st_size, st_info = struct.unpack_from(">IIIB", b, symtab + n * 16)
            name = self.cstr(d[DT["STRTAB"]] + st_name)
            if st_value and name:
                self.syms.setdefault(st_value & ~1, name)
                if st_info & 0xf == 2 and st_size:           # STT_FUNC with a size
                    self.funcsize[st_value & ~1] = st_size
            elif name:
                self.undef[n] = name
        self.got = {}
        for base, size in ((d.get(DT["RELA"]), d.get(DT["RELASZ"])), (d.get(DT["JMPREL"]), d.get(DT["PLTRELSZ"])),
                           (d.get(DT["REL"]), d.get(DT["RELSZ"]))):
            if not base or not size:
                continue
            for k in range(size // 8):
                r_offset, r_info = struct.unpack_from(">II", b, self.off(base) + k * 8)
                idx = r_info >> 8
                if idx:
                    nm = self.cstr(d[DT["STRTAB"]] + struct.unpack_from(">I", b, symtab + idx * 16)[0])
                    self.got[r_offset] = nm

    def nsym(self, d):
        if DT["HASH"] in d:                                   # nchain of the SysV hash table
            return struct.unpack_from(">II", self.b, self.off(d[DT["HASH"]]))[1]
        o = self.off(d[DT["GNU_HASH"]])
        nbuckets, symoffset, bloom_size, _ = struct.unpack_from(">4I", self.b, o)
        buckets = struct.unpack_from(">%dI" % nbuckets, self.b, o + 16 + 8 * bloom_size)
        chains, last = o + 16 + 8 * bloom_size + 4 * nbuckets, max(buckets) - symoffset
        while not struct.unpack_from(">I", self.b, chains + 4 * last)[0] & 1:
            last += 1
        return last + 1

    def off(self, va):
        for v, o, fs in self.segs:
            if v <= va < v + fs:
                return o + va - v

    def read(self, va, n):
        o = self.off(va)
        return self.b[o:o + n] if o is not None else b""

    def cstr(self, va):
        o = self.off(va)
        if o is None:
            return None
        s = self.b[o:o + 200].split(b"\0")[0].decode("latin1")
        return s if 1 <= len(s) <= 150 and all(32 <= ord(c) < 127 or c in (9, 10) for c in s) else None

    def stub_sym(self, va):
        """Name behind a lazy PLT stub `lw t9,-0x7ff0(gp); move t7,ra; jalr t9; addiu t8,zero,IDX`."""
        b = self.read(va, 16)
        if len(b) < 16:
            return None
        w = struct.unpack(">4I", b)
        if w[:3] != (0x8f998010, 0x03e0782d, 0x03200008) or w[3] >> 26 != 9 or (w[3] >> 21) & 31:
            return None
        r_off, r_info = struct.unpack_from(">II", self.b, self.off(self.d[DT["REL"]]) + (w[3] & 0xffff) * 8)
        return self.cstr(self.d[DT["STRTAB"]] + struct.unpack_from(">I", self.b, self.off(self.d[DT["SYMTAB"]]) + (r_info >> 8) * 16)[0])

    def w32(self, va):
        b = self.read(va, 4)
        return int.from_bytes(b, "big") if len(b) == 4 else None


def dis(path, target, limit=4000, stop=None):
    e = Elf(path)
    if target.startswith("0x"):
        start = int(target, 16)
    else:
        start = next(a for a, n in e.syms.items() if n == target)
    size = (stop - start) if stop else (e.funcsize.get(start) or limit)   # stop at the end of the function
    out, gp, lui, ptr = [], None, {}, {}
    for i in md.disasm(e.read(start, min(size, limit)), start):
        m, o = i.mnemonic, i.op_str
        ops = [x.strip().lstrip("$") for x in o.split(",")]
        note, val = "", None
        if m == "lui":
            lui[ops[0]] = int(ops[1], 0) << 16
        elif m == "addiu" and ops[0] == "gp" and ops[1] == "gp" and gp is None:
            lui["gp"] += int(ops[2], 0)                      # gp = GOT base (lui/addiu) ...
        elif m == "addiu" and (ops[1] in lui or ptr.get(ops[1]) is not None):
            val = (lui.get(ops[1], ptr.get(ops[1]))) + int(ops[2], 0)
        elif m == "addu" and ops[0] == "gp" and ops[2] == "t9" and gp is None:    # ... + &function
            gp, note = lui["gp"] + start, "; gp = %#x" % (lui["gp"] + start)
        elif m == "move" and ptr.get(ops[1]) is not None:
            ptr[ops[0]] = ptr[ops[1]]
        if val is not None:
            s = e.cstr(val)
            note = "; %s = %#x%s" % (ops[0], val, ' "%s"' % s if s else (" " + e.syms[val] if val in e.syms else ""))
            ptr[ops[0]], lui[ops[0]] = val, None
            lui.pop(ops[0])
        elif m == "lw" and ops[1].endswith("($gp)") and gp is not None:
            slot = gp + int(ops[1].split("(")[0], 0)
            sym, v = e.got.get(slot), e.w32(slot)
            what = sym or e.syms.get(v) or e.stub_sym(v)
            note = "; GOT -> %s" % (what or "%#x" % v)
            ptr[ops[0]] = None if what else v
        elif m in ("lw", "li", "addu", "xor", "jalr") and ops[0] in ptr:
            ptr.pop(ops[0])
        out.append("%08x  %-7s %-30s %s" % (i.address, m, o, note))
    return e, e.syms.get(start, "?"), start, out


if __name__ == "__main__":
    path, target = sys.argv[1], sys.argv[2]
    stop = int(sys.argv[4], 0) if len(sys.argv) > 4 else None
    e, fname, start, lines = dis(path, target, int(sys.argv[3], 0) if len(sys.argv) > 3 else 4000, stop)
    print("; %s :: %s @ %#x" % (path.split("/")[-1], fname, start))
    print("\n".join(lines))
