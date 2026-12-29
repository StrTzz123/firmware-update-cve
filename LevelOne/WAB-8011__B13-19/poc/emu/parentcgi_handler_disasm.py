#!/usr/bin/env python3
"""Annotated disassembly of the firmware-upload handler of LevelOne WAB-8011 www/cgi-bin/parentcgi.

usage: python3 parentcgi_handler_disasm.py <rootfs>/www/cgi-bin/parentcgi [start_va-end_va ...]

The binary has no section headers, so PLT stubs are mapped to imported names by cross-checking the GOT
address embedded in each 16-byte stub with the r_offset of .rel.plt (DT_JMPREL). LUI/ADDIU pairs that build
a pointer into the read-only segment are resolved to the C string at that address.
"""
import struct
import sys

import capstone

path = sys.argv[1]
ranges = [a.split("-") for a in sys.argv[2:]] or [["0x410c28", "0x410ce0"]]  # list of start-end (hex)
d = open(path, "rb").read()
E = ">" if d[5] == 2 else "<"
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + (capstone.CS_MODE_BIG_ENDIAN if d[5] == 2 else capstone.CS_MODE_LITTLE_ENDIAN))


def u32(o):
    return struct.unpack_from(E + "I", d, o)[0]


phoff = u32(0x1c)
phentsize, phnum = struct.unpack_from(E + "HH", d, 0x2a)
segs, dyn = [], None
for i in range(phnum):
    t, off, va, _pa, fsz, _ms, _fl, _al = struct.unpack_from(E + "8I", d, phoff + i * phentsize)
    if t == 1:
        segs.append((va, off, fsz))
    if t == 2:
        dyn = (off, fsz)


def v2o(v):
    for va, off, sz in segs:
        if va <= v < va + sz:
            return off + (v - va)
    return None


tags = {}
off, sz = dyn
for i in range(sz // 8):
    tag, val = struct.unpack_from(E + "iI", d, off + i * 8)
    if tag == 0:
        break
    tags.setdefault(tag, val)
strtab, strsz, symtab = v2o(tags[5]), tags[10], v2o(tags[6])
rel_off, rel_sz = v2o(tags[23]), tags[2]


def sym(idx):
    st_name = u32(symtab + idx * 16)
    end_ = d.index(b"\0", strtab + st_name, strtab + strsz)
    return d[strtab + st_name:end_].decode()


jmp = [(u32(rel_off + i * 8), sym(u32(rel_off + i * 8 + 4) >> 8)) for i in range(rel_sz // 8)]
name_of = {}
a = 0x402A00  # first stub (found by scanning for the lui $t7 / lw $t9 / jr $t9 layout)
for got, name in jmp:
    ins = list(md.disasm(d[v2o(a):v2o(a) + 16], a))
    hi = int(ins[0].op_str.split(",")[1], 16)
    lo = int(ins[1].op_str.split(",")[1].strip().split("(")[0], 16)
    assert ((hi << 16) + lo) & 0xffffffff == got, "PLT/GOT mismatch at %#x" % a
    name_of[a] = name
    a += 16


def cstring(v):
    o = v2o(v)
    if o is None or not (0x400000 <= v < 0x41D000):
        return None
    e = d.index(b"\0", o, o + 200)
    s = d[o:e]
    return s.decode("ascii") if len(s) > 1 and all(32 <= c < 127 for c in s) else None


for start_s, end_s in ranges:
    start, end = int(start_s, 16), int(end_s, 16)
    code = d[v2o(start):v2o(end)]
    ins = list(md.disasm(code, start))
    print("== %s: vaddr %#x-%#x (file offset %#x); capstone %s" % (path, start, end, v2o(start), capstone.__version__))
    print("# PLT stubs resolved: %d (0x402a00..%#x); comments after ';' are derived from .rel.plt and the string table" % (len(name_of), a - 16))
    his = {}
    for x in ins:
        cmt = ""
        ops = [o.strip() for o in x.op_str.split(",")]
        if x.mnemonic == "lui" and len(ops) == 2 and ops[1].startswith("0x"):
            his[ops[0]] = int(ops[1], 16) << 16
        elif x.mnemonic == "addiu" and len(ops) == 3 and ops[0] == ops[1] and ops[0] in his and ops[2].startswith("-0x"):
            v = (his[ops[0]] - int(ops[2][3:], 16)) & 0xffffffff
            s = cstring(v)
            cmt = "; %s = %#x" % (ops[0], v) + (' = "%s"' % s if s else "")
            his.pop(ops[0], None)
        elif x.mnemonic == "jal":
            t = int(x.op_str, 16)
            cmt = "; " + name_of.get(t, "sub_%x" % t)
        print("%#08x:  %-6s %-26s%s" % (x.address, x.mnemonic, x.op_str, ("   " + cmt) if cmt else ""))
