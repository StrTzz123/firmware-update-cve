#!/usr/bin/env python3
"""Annotated ARM (Thumb/ARM) disassembly helper for the Brickcom B06-04 report.

Resolves PLT stubs (via .rel.plt), pc-relative literal pools and pc-relative
address materialisations to the string they point at, so that a listing such as
    1f78 <deal_extraction_file>
    ...
    2010    bl    0xb00 <system@plt>
            ; ref 0x3208 "nandwrite -p /dev/mtd1 %s; sync"
can be used directly as report evidence.

Usage: python -I disasm.py <elf> <start_hex> <end_hex|+size_hex> [out.txt]
The ELF is only read, never executed. Addresses are file/virtual offsets of the
shared object (vaddr == file offset for these old non-separated-code libraries).
"""
import struct, sys, re

try:
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
except Exception as e:  # pragma: no cover
    sys.exit("capstone missing: %s" % e)


class Elf:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        d = self.data
        assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1, "ELF32 LE expected"
        (self.e_type, self.e_machine, _v, self.e_entry, self.e_phoff, self.e_shoff, _f,
         self.e_ehsize, self.e_phentsize, self.e_phnum, self.e_shentsize, self.e_shnum,
         self.e_shstrndx) = struct.unpack_from("<HHIIIIIHHHHHH", d, 16)
        self.sections = []
        for i in range(self.e_shnum):
            off = self.e_shoff + i * self.e_shentsize
            name, typ, flags, addr, offset, size, link, info, align, entsize = struct.unpack_from(
                "<IIIIIIIIII", d, off)
            self.sections.append(dict(name_off=name, type=typ, flags=flags, addr=addr, offset=offset,
                                      size=size, link=link, info=info, entsize=entsize, index=i))
        shstr = self.sections[self.e_shstrndx]
        for s in self.sections:
            e = d.index(b"\0", shstr["offset"] + s["name_off"])
            s["name"] = d[shstr["offset"] + s["name_off"]:e].decode()
        self.by_name = {s["name"]: s for s in self.sections}

    def sec(self, name):
        return self.by_name[name]

    def dynsyms(self):
        """[(st_value, st_size, st_info, st_shndx, name)]"""
        ds, st = self.sec(".dynsym"), self.sec(".dynstr")
        out = []
        for i in range(ds["size"] // 16):
            nameoff, v, sz, info, other, shndx = struct.unpack_from("<IIIBBH", self.data, ds["offset"] + 16 * i)
            e = self.data.index(b"\0", st["offset"] + nameoff)
            out.append((v, sz, info, shndx, self.data[st["offset"] + nameoff:e].decode("latin1")))
        return out

    def relplt(self):
        """[(got_addr, name)] in .rel.plt order (== PLT entry order on ARM)."""
        rp = self.sec(".rel.plt")
        syms = self.dynsyms()
        out = []
        for i in range(rp["size"] // 8):
            r_offset, r_info = struct.unpack_from("<II", self.data, rp["offset"] + 8 * i)
            out.append((r_offset, syms[r_info >> 8][4]))
        return out

    def cstr(self, addr, maxlen=80):
        """Return the NUL-terminated printable string at vaddr, or None."""
        off = self.vaddr_off(addr)
        if off is None:
            return None
        e = self.data.find(b"\0", off, off + maxlen)
        if e < 0:
            return None
        b = self.data[off:e]
        if not b:
            return None
        if all(32 <= c < 127 or c in (9, 10, 13) for c in b):
            # keep control characters visible so that every listing line stays on one line
            return b.decode("latin1").replace("\\", "\\\\").replace("\n", "\\n").replace("\t", "\\t").replace("\r", "\\r")
        return None

    def vaddr_off(self, addr):
        for s in self.sections:
            if s["type"] != 8 and s["addr"] <= addr < s["addr"] + s["size"]:  # not NOBITS
                return s["offset"] + (addr - s["addr"])
        return None

    def word(self, addr):
        off = self.vaddr_off(addr)
        if off is None or off + 4 > len(self.data):
            return None
        return struct.unpack_from("<I", self.data, off)[0]


def build(elf):
    md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    syms = elf.dynsyms()
    funcs = {}
    for v, sz, info, shndx, name in syms:
        if v and (info >> 4) in (1, 2) and (info & 0xf) == 2:  # GLOBAL/WEAK FUNC, defined
            funcs.setdefault(v & ~1, name)
    # PLT stubs: decode each 12-byte stub and derive its GOT slot
    plt_names = {}
    rel = dict(elf.relplt())
    plt = elf.by_name.get(".plt")
    if plt:
        base = plt["addr"]
        for i in range((plt["size"] - 20) // 12):
            a = base + 20 + 12 * i
            w = [elf.word(a + 4 * k) for k in range(3)]
            if w[0] is None:
                break
            # add ip, pc, #imm8 rot ; add ip, ip, #imm8 rot ; ldr pc, [ip, #imm]!
            def imm12(x):  # ARM modified immediate: imm8 ror (2*rotate_imm)
                rot = ((x >> 8) & 0xF) * 2
                imm = x & 0xFF
                return ((imm >> rot) | (imm << (32 - rot))) & 0xFFFFFFFF if rot else imm
            # masks: add ip,pc,#imm / add ip,ip,#imm / ldr pc,[ip,#imm]! (U=1,W=1,L=1)
            if (w[0] & 0x0FFF0000) == 0x028F0000 and (w[1] & 0x0FFF0000) == 0x028C0000 and \
               (w[2] & 0x0FF00000) == 0x05B00000:
                got = (a + 8 + imm12(w[0]) + imm12(w[1]) + (w[2] & 0xFFF)) & 0xFFFFFFFF
                if got in rel:
                    plt_names[a] = rel[got]
    return md, funcs, plt_names


def sext32(v):
    return v - 0x100000000 if v & 0x80000000 else v


def listing(elf, start, end, sym_hint=None):
    md, funcs, plt_names = build(elf)
    off = elf.vaddr_off(start)
    if off is None:
        sys.exit("start 0x%x is not inside a PROGBITS section" % start)
    lines = []
    code = elf.data[off:off + (end - start)]
    lit = {}        # reg -> last pc-relative literal loaded
    gotbase = None  # value of the GOT base register (r4 here: ldr r4,[pc]; add r4,pc,r4)
    for ins in md.disasm(code, start):
        a = ins.address
        mn, ops = ins.mnemonic, ins.op_str
        note = ""
        if mn.startswith("bl") or mn == "b" or mn.startswith("b.") or mn.startswith("cbz") or mn.startswith("cbnz"):
            if ops.startswith("#0x"):
                tgt = int(ops[1:].split()[0], 16)
                if tgt in plt_names:
                    note = "<%s@plt>" % plt_names[tgt]
                elif (tgt & ~1) in funcs:
                    note = "<%s%s>" % (funcs[tgt & ~1], "" if tgt in funcs else " (thumb)")
        if "[pc, #" in ops and mn.startswith("ldr"):
            m2 = re.search(r"\[pc, #(-?0x[0-9a-f]+|-?\d+)\]", ops)
            rd = ops.split(",")[0].strip()
            if m2:
                la = (a + 8 + int(m2.group(1), 0)) & ~3
                w = elf.word(la)
                if w is not None:
                    lit[rd] = w
                    s = elf.cstr(w) if 0x1000 < w < len(elf.data) else None
                    note = "; [%s]=0x%x%s" % (rd, w, ' -> "%s"' % s if s else "")
        parts = [p.strip() for p in ops.split(",")]
        # any other write to a tracked register invalidates the tracked value
        if parts and re.match(r"^r\d+$", parts[0]) and not (
                mn == "add" or (mn == "ldr" and "[pc" in ops)):
            lit.pop(parts[0], None)
        if mn == "add" and len(parts) == 3 and re.match(r"^r\d+$", parts[0]) and not (
                (parts[2] in lit and parts[1] == "pc") or
                (gotbase is not None and ("r4" in parts[1:3]) and any(p in lit for p in parts[1:3])) or
                (parts[1] in lit and parts[2].startswith("#"))):
            lit.pop(parts[0], None)
        if mn == "add" and len(parts) == 3 and parts[2] in lit and parts[1] == "pc":
            # add rD, pc, rX  (rX = pc-relative offset literal)
            v = (a + 8 + sext32(lit[parts[2]])) & 0xFFFFFFFF
            lit[parts[0]] = v
            s = elf.cstr(v) if 0x1000 < v < 0xb620 else None
            note = "; %s=0x%x%s" % (parts[0], v, ' -> "%s"' % s if s else "")
            if parts[0] == "r4":          # ldr r4,[pc]; add r4,pc,r4 -> GOT base
                gotbase = v
                note += " (GOT base)"
        elif mn == "add" and len(parts) == 3 and gotbase is not None and (parts[1] == "r4" or parts[2] == "r4"):
            other = parts[2] if parts[1] == "r4" else parts[1]
            if other in lit:
                pass
                v = (gotbase + sext32(lit[other])) & 0xFFFFFFFF
                lit[parts[0]] = v
                s = elf.cstr(v) if 0x1000 < v < 0xb620 else None   # .rodata only
                note = "; %s=0x%x%s" % (parts[0], v, ' -> "%s"' % s if s else "")
        elif mn == "add" and len(parts) == 3 and parts[1] in lit and parts[2].startswith("#"):
            v = (sext32(lit[parts[1]]) + int(parts[2][1:], 0)) & 0xFFFFFFFF
            lit[parts[0]] = v
            s = elf.cstr(v) if 0x1000 < v < 0xb620 else None
            note = "; %s=0x%x%s" % (parts[0], v, ' -> "%s"' % s if s else "")
        elif mn == "ldr" and len(parts) == 2 and parts[1].startswith("[r4") and gotbase is not None:
            m3 = re.match(r"\[r4(?:, #(-?0x[0-9a-f]+|\d+))?\]?(!?)", parts[1])
            if m3:
                slot = (gotbase + int(m3.group(1) or "0", 0)) & 0xFFFFFFFF
                w = elf.word(slot)
                note = "; GOT[0x%x]=%s" % (slot, "0x%x" % w if w is not None else "?")
        lines.append("%6x    %-8s %s%s" % (a, mn, ops, note))
    return lines


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    elf = Elf(sys.argv[1])
    a2 = sys.argv[2]
    if "+" in a2:                       # "<start>+<size>" given as one token
        a2, plus = a2.split("+", 1)
        argv3 = "+" + plus
    else:
        argv3 = sys.argv[3] if len(sys.argv) > 3 else None
    start = int(a2, 16)
    if argv3 is None:
        end = start + 0x40
    elif argv3.startswith("+"):
        end = start + int(argv3[1:], 16)
    else:
        end = int(argv3, 16)
    lines = listing(elf, start, end, start)
    out = "\n".join(lines) + "\n"
    if len(sys.argv) > 4:
        open(sys.argv[4], "w").write(out)
    else:
        sys.stdout.write(out)


if __name__ == "__main__":
    main()
