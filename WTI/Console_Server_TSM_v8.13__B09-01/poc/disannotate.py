#!/usr/bin/env python3
"""Annotated ARM disassembly for the B09-01 binaries (bin/brmd5, bin/server of the WTI TSM v8.13
rootfs): literal-pool loads and movw/movt pairs are resolved to values / C strings, and `bl` targets
inside .plt are named from the .rel.plt order (capstone from the iotverify conda env).

Usage: python3 -I disannotate.py <elf> <start_hex> <end_hex>
"""
import struct, sys
from pathlib import Path
import capstone

elf = Path(sys.argv[1]).read_bytes()
start, end = int(sys.argv[2], 16), int(sys.argv[3], 16)

phoff, phentsize, phnum = struct.unpack_from("<I", elf, 28)[0], struct.unpack_from("<H", elf, 42)[0], struct.unpack_from("<H", elf, 44)[0]
shoff, shentsize, shnum, shstrndx = struct.unpack_from("<I", elf, 32)[0], struct.unpack_from("<H", elf, 46)[0], struct.unpack_from("<H", elf, 48)[0], struct.unpack_from("<H", elf, 50)[0]
segs, sections = [], {}
for i in range(phnum):
    p_type, p_offset, p_vaddr, _, p_filesz, _, _, _ = struct.unpack_from("<8I", elf, phoff + i * phentsize)
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz))
shstr = struct.unpack_from("<I", elf, shoff + shstrndx * shentsize + 16)[0]  # sh_offset of .shstrtab


def shname(off):
    e = elf.find(b"\0", shstr + off)
    return elf[shstr + off:e].decode()


for i in range(shnum):
    name, typ, _, addr, off, size, link, info, _, entsize = struct.unpack_from("<10I", elf, shoff + i * shentsize)
    sections[shname(name)] = (typ, addr, off, size, link, entsize)


def v2o(v):
    for va, off, sz in segs:
        if va <= v < va + sz:
            return off + (v - va)
    return None


# PLT stub -> imported symbol name (PLT0 is 20 bytes, the stubs are 12 bytes each)
plt = {}
if ".plt" in sections and ".rel.plt" in sections:
    _, paddr, _, psize, _, _ = sections[".plt"]
    _, raddr, roff, rsize, _, rentsize = sections[".rel.plt"]
    names = []
    for i in range(rsize // rentsize):
        r_info = struct.unpack_from("<I", elf, roff + i * rentsize + 4)[0]
        symidx = r_info >> 8
        symoff = sections[".dynsym"][2] + symidx * 16
        nameoff = struct.unpack_from("<I", elf, symoff)[0]
        e = elf.find(b"\0", sections[".dynstr"][2] + nameoff)
        names.append(elf[sections[".dynstr"][2] + nameoff:e].decode().split("@")[0])
    assert (psize - 20) % 12 == 0 and (psize - 20) // 12 == len(names), "unexpected .plt layout"
    for i, n in enumerate(names):
        plt[paddr + 20 + 12 * i] = n


def word(v):
    o = v2o(v)
    return struct.unpack_from("<I", elf, o)[0] if o is not None else None


def cstr(v, maxlen=200):
    o = v2o(v)
    if o is None:
        return None
    e = elf.find(b"\0", o, o + maxlen)
    if e <= o or e - o > maxlen:
        return None
    s = elf[o:e]
    if all(9 <= c < 127 for c in s) and sum(32 <= c < 127 for c in s) >= len(s) * 0.5:
        return s.decode("latin1").replace("\n", "<LF>")  # real newline byte of a multi-line string
    return None


md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
o = v2o(start)
insns = list(md.disasm(elf[o:o + (end - start)], start))
low, absaddr = {}, {}
for ins in insns:
    parts = [p.strip() for p in ins.op_str.split(",")]
    if ins.mnemonic in ("movw", "movt") and len(parts) == 2 and parts[1].startswith("#"):
        try:
            imm = int(parts[1][1:], 0)
        except ValueError:
            continue
        if ins.mnemonic == "movw":
            low[parts[0]] = imm
        elif parts[0] in low:
            absaddr[ins.address] = (imm << 16) | low.pop(parts[0])
for ins in insns:
    op, notes = ins.op_str, []
    if ins.mnemonic.startswith("ldr") and "[pc" in op and "#" in op:
        try:
            imm = int(op.split("#")[1].rstrip("]"), 0)
        except ValueError:
            imm = 0
        addr = ((ins.address + 8) & ~3) + imm
        w = word(addr)
        if w is not None:
            notes.append("[%#x]=%#x" % (addr, w))
            s = cstr(w)
            if s:
                notes.append('"%s"' % s)
    if ins.address in absaddr:
        a = absaddr[ins.address]
        notes.append("=%#x" % a)
        s = cstr(a)
        if s:
            notes.append('"%s"' % s)
    if ins.mnemonic in ("bl", "b", "b.w", "blx") and op.startswith("#"):
        try:
            t = int(op[1:], 0)
        except ValueError:
            t = None
        if t in plt:
            notes.append("<%s>" % plt[t])
    print("%08x  %-8s %-36s %s" % (ins.address, ins.mnemonic, op, "; ".join(notes)))
