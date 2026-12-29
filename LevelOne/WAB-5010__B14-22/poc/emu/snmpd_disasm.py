#!/usr/bin/env python3
"""Annotated disassembly of the stripped big-endian MIPS binary sbin/snmpd (LevelOne WAB-5010).

usage: snmpd_disasm.py <rootfs>/sbin/snmpd ranges <start_va>-<end_va> ...   annotated listing
       snmpd_disasm.py <rootfs>/sbin/snmpd xref <va>                        jal / literal references to <va>
       snmpd_disasm.py <rootfs>/sbin/snmpd strings <start> <end>            strings in a file-offset range

The binary has no section headers: PLT stubs (lui $t7 / lw $t9,lo($t7) / jr $t9 / addiu $t8) are mapped to
imported names through the GOT address embedded in each stub and the r_offset of .rel.plt (DT_JMPREL).
lui/addiu pairs that build a pointer into the read-only segment are resolved to the C string at that address.
"""
import struct
import sys

import capstone

path, mode = sys.argv[1], sys.argv[2]
d = open(path, "rb").read()
E = ">" if d[5] == 2 else "<"
BE = d[5] == 2
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + (capstone.CS_MODE_BIG_ENDIAN if BE else capstone.CS_MODE_LITTLE_ENDIAN))
u32 = lambda o: struct.unpack_from(E + "I", d, o)[0]
phoff = u32(0x1c)
phentsize, phnum = struct.unpack_from(E + "HH", d, 0x2a)
segs, dyn = [], None
for i in range(phnum):
    t, off, va, _pa, fsz, _ms, fl, _al = struct.unpack_from(E + "8I", d, phoff + i * phentsize)
    if t == 1:
        segs.append((va, off, fsz, fl))
    if t == 2:
        dyn = (off, fsz)


def v2o(v):
    for va, off, sz, fl in segs:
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
    return d[strtab + st_name:d.index(b"\0", strtab + st_name, strtab + strsz)].decode()


jmp = [(u32(rel_off + i * 8), sym(u32(rel_off + i * 8 + 4) >> 8)) for i in range(rel_sz // 8)]
got2name = dict(jmp)
name_of = {}
stubs = []
for va, off, fsz, fl in segs:
    if not fl & 1:
        continue
    for o in range(off, off + fsz - 16, 4):
        w0, w1, w2 = u32(o), u32(o + 4), u32(o + 8)
        if w0 & 0xFFFF0000 == 0x3C0F0000 and w1 & 0xFFFF0000 == 0x8DF90000 and w2 == 0x03200008:
            lo = w1 & 0xFFFF
            got = ((w0 & 0xFFFF) << 16) + (lo - 0x10000 if lo >= 0x8000 else lo)
            stubs.append((va + (o - off), got))
# lazy-binding stubs appear in .rel.plt order, 16 bytes apart; verify through the GOT address when it is a
# JMPREL r_offset, otherwise trust the order
gots = [g for _, g in jmp]
base = stubs[0][0]
for i, (a, got) in enumerate(stubs):
    assert a == base + 16 * i, (hex(a), i)
    if got in got2name:
        name_of[a] = got2name[got]
    elif i < len(jmp):
        name_of[a] = jmp[i][1] + "?"


RO_LO, RO_HI = 0x400000, (segs[0][0] + segs[0][2])


def cstring(v):
    o = v2o(v)
    if o is None or not (RO_LO <= v < RO_HI):
        return None
    e = d.find(b"\0", o, o + 300)
    if e < 0:
        return None
    s = d[o:e]
    return s.decode("latin-1") if len(s) > 1 and all(32 <= c < 127 or c in (9, 10, 13) for c in s) else None


def dis(a0, a1):
    hi = {}
    o = v2o(a0)
    for ins in md.disasm(d[o:v2o(a1)], a0):
        note = ""
        ops = [x.strip() for x in ins.op_str.split(",")]
        if ins.mnemonic == "jal":
            t = int(ops[0], 16)
            note = "  ; -> %s" % name_of.get(t, "sub_%x" % t)
        elif ins.mnemonic == "lui" and len(ops) == 2:
            hi[ops[0].lstrip("$")] = int(ops[1], 16) << 16
        elif ins.mnemonic in ("addiu", "ori", "lw", "lbu", "lhu", "sw") and len(ops) >= 3 and ops[1].lstrip("$") in hi:
            imm_s = ops[2].split("(")[0]
            imm = int(imm_s, 0)
            v = (hi[ops[1].lstrip("$")] + imm) & 0xFFFFFFFF
            s = cstring(v) if ins.mnemonic == "addiu" else None
            note = "  ; = 0x%x%s" % (v, ' "%s"' % s.replace("\n", "\\n") if s else "")
            if ins.mnemonic == "addiu" and ops[0] == ops[1] and s is None and v2o(v) is not None:
                note += " (data)"
            if s:
                hi.pop(ops[1].lstrip("$"))
            elif ins.mnemonic == "addiu" and ops[0] == ops[1]:
                hi[ops[0].lstrip("$")] = v
        print("%08x  %-8s %-28s%s" % (ins.address, ins.mnemonic, ins.op_str, note))


if mode == "ranges":
    for r in sys.argv[3:]:
        a0, a1 = (int(x, 16) for x in r.split("-"))
        print("---- %x-%x" % (a0, a1))
        dis(a0, a1)
elif mode == "xref":
    t = int(sys.argv[3], 16)
    n = 0
    for va, off, fsz, fl in segs:
        for o in range(off, off + fsz - 3, 4):
            w = u32(o)
            if (w >> 26 == 3 and (w & 0x3FFFFFF) << 2 == t) or (w == t):
                print("%08x: %08x%s" % (va + o - off, w, " jal" if w >> 26 == 3 else " literal"))
                n += 1
    print("xrefs:", n)
elif mode == "strings":
    lo, hi_ = int(sys.argv[3], 16), int(sys.argv[4], 16)
    a = lo
    while a < hi_:
        e = d.find(b"\0", a)
        if e > a + 1:
            print("%06x %s" % (a, d[a:e].decode("latin-1")))
        a = e + 1

elif mode == "xref2":   # lui/addiu(ori) pairs that build <va> (rodata string / data addresses)
    import collections
    t = int(sys.argv[3], 16)
    hi = {}
    n = 0
    for va, off, fsz, fl in segs:
        if not fl & 1:
            continue
        for o in range(off, off + fsz - 4, 4):
            w = u32(o)
            op, rs, rt, imm = w >> 26, (w >> 21) & 31, (w >> 16) & 31, w & 0xFFFF
            a = va + o - off
            if op == 0x0F:                                   # lui rt, imm
                hi[rt] = ((imm << 16) - 0x100000000 if imm >= 0x8000 else imm << 16, a)
            elif op in (0x09, 0x0D) and rs in hi and a - hi[rs][1] <= 40:   # addiu/ori rt, rs, imm
                simm = imm - 0x10000 if (op == 0x09 and imm >= 0x8000) else imm
                if (hi[rs][0] + simm) & 0xFFFFFFFF == t:
                    print("%08x: %s builds 0x%x  (lui at %08x)" % (a, "addiu" if op == 9 else "ori", t, hi[rs][1])); n += 1
    print("xrefs:", n)
