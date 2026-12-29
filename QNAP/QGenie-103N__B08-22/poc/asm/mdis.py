#!/usr/bin/env python3
"""B08-22 verification helper: capstone disassembly of a function of the vendor MIPS LE ELFs (no section headers),
with GOT->PLT symbol resolution (DT_JMPREL), dynsym function sizes, string annotation and simple constant tracking.
usage: mdis.py <elf> <symbol|hexaddr> [max_bytes]"""
import struct, sys
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN

path, target = sys.argv[1], sys.argv[2]
maxb = int(sys.argv[3], 0) if len(sys.argv) > 3 else 0x2000
d = open(path, "rb").read()
assert d[:4] == b"\x7fELF" and d[4] == 1 and d[5] == 1, "ELF32 LE expected"
e_phoff = struct.unpack_from("<I", d, 0x1c)[0]
e_phentsize, e_phnum = struct.unpack_from("<HH", d, 0x2a)
ph = [struct.unpack_from("<8I", d, e_phoff + i * e_phentsize) for i in range(e_phnum)]


def v2o(v):
    for p in ph:
        if p[0] == 1 and p[2] <= v < p[2] + p[4]:
            return v - p[2] + p[1]
    raise ValueError(hex(v))


# dynamic segment
dyn = {}
for p in ph:
    if p[0] == 2:
        o = v2o(p[3])  # the vendor ELFs carry a stale p_offset in PT_DYNAMIC: map the virtual address instead
        while True:
            tag, val = struct.unpack_from("<iI", d, o)
            o += 8
            if tag == 0:
                break
            dyn.setdefault(tag, val)
symtab, strtab = v2o(dyn[6]), v2o(dyn[5])
nchain = 0
for p in ph:
    if p[0] == 6:  # PT_HASH: nbucket, nchain
        nchain = struct.unpack_from("<I", d, p[1] + 4)[0]
syms = {}
for i in range(nchain):
    nm, val, size, info, other, shn = struct.unpack_from("<IIIBBH", d, symtab + i * 16)
    nmo = strtab + nm
    nm = d[nmo: d.index(b"\0", nmo)].decode("latin1")
    if nm and shn != 0:
        syms.setdefault(val, []).append((nm, size))
got = {}
for i in range(dyn.get(2, 0) // 8):  # DT_PLTRELSZ
    r_off, r_info = struct.unpack_from("<II", d, dyn[23] + i * 8)  # DT_JMPREL
    got[r_off] = (lambda nmo: d[nmo: d.index(b"\0", nmo)].decode("latin1"))(strtab + struct.unpack_from("<I", d, symtab + (r_info >> 8) * 16)[0])
    nmo = strtab + struct.unpack_from("<I", d, symtab + (r_info >> 8) * 16)[0]
    got[r_off] = d[nmo: d.index(b"\0", nmo)].decode("latin1")


datarel = {}
for i in range(dyn.get(18, 0) // 8):  # DT_RELSZ
    r_off, r_info = struct.unpack_from("<II", d, dyn[17] + i * 8)  # DT_REL
    if r_info >> 8:
        nmo = strtab + struct.unpack_from("<I", d, symtab + (r_info >> 8) * 16)[0]
        datarel.setdefault(r_off, d[nmo: d.index(b"\0", nmo)].decode("latin1"))


func_ranges, objs = [], {}
for val, lst in syms.items():
    for nm, sz in lst:
        if sz:
            func_ranges.append((val, val + sz - 1, nm))
        else:
            objs.setdefault(val, nm)


def fname(v):
    for lo, hi, nm in func_ranges:
        if lo <= v <= hi:
            return nm
    return None


LOCAL_GOTNO = dyn.get(0x7000000A, 0)
GOTSYM = 11


def plt_name(v):
    """a GOT word that points at a PLT stub inside the binary: resolve the lazy slot the stub jumps through"""
    try:
        o = v2o(v)
    except Exception:
        return None
    for k in range(6):
        w = struct.unpack_from("<I", d, o + 4 * k)[0]
        if w & 0xFFFF0000 == 0x8F990000:          # lw $t9, off($gp)
            off = w & 0xFFFF
            if off >= 0x8000:
                off -= 0x10000
            n = (0x7FF0 + off) // 4
            i = n - LOCAL_GOTNO + GOTSYM
            if 0 <= i < nchain:
                nmo = strtab + struct.unpack_from("<I", d, symtab + i * 16)[0]
                return d[nmo: d.index(b"\0", nmo)].decode("latin1")
    return None


def cstr(v, n=70):
    try:
        o = v2o(v)
    except ValueError:
        return None
    e = d.find(b"\0", o, o + n)
    s = d[o:e if e >= 0 else o + n]
    if not s or any(c < 9 or c > 126 for c in s):
        return None
    return s.decode("latin1")


if target.startswith("0x"):
    addr, size = int(target, 16), maxb
else:
    hits = [(v, sz) for v, l in syms.items() for nm, sz in l if nm == target]
    assert hits, "symbol not found: %s" % target
    addr = hits[0][0]
    size = min(hits[0][1] or maxb, maxb)
md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
md.detail = False
regs = {}
print("== %s  %s @ 0x%x size %d ==" % (path.rsplit("/", 1)[-1], target, addr, size))
CLOB = ("$v0", "$v1", "$a0", "$a1", "$a2", "$a3", "$t0", "$t1", "$t2", "$t3", "$t4", "$t5", "$t6", "$t7", "$t8", "$t9")
for ins in md.disasm(d[v2o(addr): v2o(addr) + size], addr):
    m, op = ins.mnemonic, ins.op_str
    note = ""
    parts = [x.strip() for x in op.split(",")]
    try:
        if m == "lui":
            regs[parts[0]] = int(parts[1], 0) << 16
        elif m == "li":
            regs[parts[0]] = int(parts[1], 0)
        elif m == "move":
            regs[parts[0]] = regs.get(parts[1]) if parts[1] in regs else None
            if parts[0] not in regs:
                regs.pop(parts[0], None)
        elif m in ("addiu", "ori", "xori") and parts[1] in regs and parts[1] in regs:
            v = int(parts[2], 0)
            b = regs[parts[1]]
            regs[parts[0]] = {"addiu": (b + v) & 0xFFFFFFFF, "ori": b | v, "xori": b ^ v}[m]
            if m == "addiu":
                s = cstr(regs[parts[0]])
                if s:
                    note = "0x%x %r" % (regs[parts[0]], s)
        elif m == "addu" and parts[1] in regs and parts[2] in regs:
            regs[parts[0]] = (regs[parts[1]] + regs[parts[2]]) & 0xFFFFFFFF
        elif m in ("lw", "lbu", "lb") and parts[1].endswith("($gp)") and len(parts) == 2:
            slot = (dyn.get(3, 0) + 0x7FF0 + int(parts[1].split("(")[0], 0)) & 0xFFFFFFFF
            note = ""
            try:
                v = struct.unpack_from("<I", d, v2o(slot))[0]      # the GOT words are filled at link time (no PLT relocs)
            except Exception:
                v = 0
            fn = fname(v) or plt_name(v)
            if fn:
                note = "GOT -> %s" % fn
            elif v:
                obj = objs.get(v)
                note = "GOT -> %s" % ((obj + " ") if obj else "") + "0x%x" % v
                if 0x400000 <= v < 0x600000:
                    regs[parts[0]] = v
            if note:
                print("  %6x: %-8s %-36s %s" % (ins.address, m, op, "# " + note))
            continue
        elif m in ("lw", "lbu", "lb"):
            regs.pop(parts[0], None)
        elif m == "jal":
            note = "+".join(nm for nm, _ in syms.get(int(parts[0], 0), []))
        if m in ("jalr", "jal"):
            for r in CLOB:
                regs.pop(r, None)
        elif m not in ("lui", "li", "move", "addiu", "ori", "xori", "addu", "lw", "lbu", "lb", "sw", "sb", "jr", "nop",
                       "b", "beq", "bne", "beqz", "bnez", "bgez", "bltz", "blez", "bgtz", "swl", "swr", "lwl", "lwr",
                       "mult", "multu", "div", "divu", "mtlo", "mthi", "sllv", "srlv", "srav", "movz", "movn", "slt", "sltu", "slti", "sltiu", "bal"):
            regs.pop(parts[0], None)
    except Exception as ex:  # never fail the listing
        note = "?" + str(ex)
    print("  %6x: %-8s %-36s %s" % (ins.address, m, op, ("# " + note) if note else ""))
