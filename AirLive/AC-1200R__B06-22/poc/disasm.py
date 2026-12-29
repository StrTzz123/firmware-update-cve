#!/usr/bin/env python3
"""B06-22 step 2: annotated capstone disassembly of fmupload.cgi (pyelftools + capstone, conda env).

usage: disasm.py <fmupload.cgi> <out.asm>
The binary uses the old ".MIPS.stubs" lazy-binding style (no relocation sections):
GOT[i] for i >= DT_MIPS_LOCAL_GOTNO <-> dynsym[DT_MIPS_GOTSYM + i - LOCAL_GOTNO]
(defined functions hold their address, undefined imports hold a lazy stub inside .MIPS.stubs).
"""
import struct, sys
from pathlib import Path
from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
from elftools.elf.elffile import ELFFile

path, outp = sys.argv[1], sys.argv[2]
f = open(path, "rb")
elf = ELFFile(f)
segs = [(s["p_vaddr"], s["p_offset"], s["p_filesz"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
raw = Path(path).read_bytes()
secs = {s.name: s for s in elf.iter_sections()}
GOT_BASE, GP, GOT_SIZE = 0x443750, 0x44B740, 0xF0


def rd(va, n):
    for v, o, sz in segs:
        if v <= va < v + sz:
            return raw[o + va - v:o + va - v + n]
    return b""


def u32(va):
    b = rd(va, 4)
    return struct.unpack("<I", b)[0] if len(b) == 4 else None


def cstr(va, maxlen=90):
    b = rd(va, maxlen)
    s = b.split(b"\0")[0]
    if len(s) >= 1 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


LOCAL_GOTNO = GOTSYM = None
for t in secs[".dynamic"].iter_tags():
    if t.entry.d_tag == "DT_MIPS_LOCAL_GOTNO":
        LOCAL_GOTNO = t.entry.d_val
    if t.entry.d_tag == "DT_MIPS_GOTSYM":
        GOTSYM = t.entry.d_val
dyn = [sym for sym in secs[".dynsym"].iter_symbols()]
funcname = {sym["st_value"]: sym.name for sym in dyn if sym["st_info"]["type"] == "STT_FUNC" and sym["st_value"]
            and sym["st_shndx"] != "SHN_UNDEF"}
STUB_LO = secs[".MIPS.stubs"]["sh_addr"]
STUB_HI = STUB_LO + secs[".MIPS.stubs"]["sh_size"]
# data objects exported by the binary (g_stHttpRequest) and libc data (stdin/stdout) live in GOT slots too
dataname = {sym.name: GOT_BASE + 4 * (LOCAL_GOTNO + i - GOTSYM) for i, sym in enumerate(dyn)
            if i >= GOTSYM and sym.name in ("stdin", "stdout", "g_stHttpRequest")}


def got2name(addr):
    i = (addr - GOT_BASE) // 4
    if addr < GOT_BASE or addr >= GOT_BASE + GOT_SIZE:
        return None
    val = u32(addr)
    if val in funcname and not (STUB_LO <= val < STUB_HI):
        return funcname[val]
    if val is not None and STUB_LO <= val < STUB_HI and i >= LOCAL_GOTNO:
        k = GOTSYM + i - LOCAL_GOTNO
        if k < len(dyn):
            return dyn[k].name
    return None


names = {0x402530: "checksum16(data,len) @0x402530", 0x4025C8: "main", 0x402E34: "ERR_format(Status=33)",
         0x403510: "str_REQUEST_URI", 0x40351C: "str_CSYS", 0x40353C: "str_RN77", 0x403578: "str_/etc/version"}
names.update({v: k for k, v in funcname.items()})


def dis(lo, hi, title):
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 + CS_MODE_LITTLE_ENDIAN)
    insns = list(md.disasm(rd(lo, hi - lo), lo))
    targets = set()
    for i in insns:
        if i.mnemonic[0] in "jb" and i.op_str.startswith("0x"):
            targets.add(int(i.op_str, 0))
    regs = {}
    lines = ["; ==== %s  (0x%X-0x%X) ====" % (title, lo, hi)]
    caller_saved = ["a0", "a1", "a2", "a3", "v0", "v1"] + ["t%d" % k for k in range(10)] + ["ra", "at"]
    for i in insns:
        note = []
        if i.address in targets:
            regs = {k: v for k, v in regs.items() if k == "gp"}
        m = i.mnemonic
        ops = [o.strip().replace("$", "") for o in i.op_str.split(",")] if i.op_str else []
        if m == "lui" and len(ops) == 2:
            regs[ops[0]] = int(ops[1], 0) << 16
        elif m == "addu" and ops == ["gp", "gp", "t9"]:
            regs["gp"] = GP
        elif m in ("addiu", "addu", "addi", "or") and len(ops) == 3:
            if ops[1] == "gp":
                regs["gp"] = GP
            src = regs.get(ops[1], 0 if ops[1] == "zero" else None)
            try:
                imm = int(ops[2], 0)
            except ValueError:
                imm = None
            if src is not None and imm is not None:
                regs[ops[0]] = src + imm
            else:
                regs.pop(ops[0], None)
        elif m == "move" and len(ops) == 2:
            if ops[1] in regs:
                regs[ops[0]] = regs[ops[1]]
            else:
                regs.pop(ops[0], None)
        elif m in ("lw", "lwu", "lhu", "lb", "lbu") and len(ops) == 2 and "(" in ops[1]:
            r, base = ops[1].split("(")
            base = base.rstrip(")")
            if base in regs or base == "gp":
                regs["gp"] = GP
                addr = regs.get(base, GP) + (int(r, 0) if r else 0)
                val = u32(addr)
                nm = got2name(addr)
                if m == "lw" and nm and val is not None and not (0x400000 <= val < 0x401000):
                    note.append("-> %s" % nm)
                    regs[ops[0]] = ("fn", nm)
                elif val is not None:
                    s = cstr(val) if val else None
                    note.append("=[0x%08X]" % val)
                    if s:
                        note.append("%r" % s)
                    regs[ops[0]] = val
            else:
                regs.pop(ops[0], None)
        elif m in ("jal", "jalr", "j", "bal") and ops:
            if ops[0] in regs and isinstance(regs[ops[0]], tuple):
                note.append("CALL %s" % regs[ops[0]][1])
            elif ops[0].startswith("0x"):
                t = int(ops[0], 0)
                if t in names:
                    note.append("<%s>" % names[t])
                if m in ("jal", "bal"):
                    note.append("CALL")
            for r_ in caller_saved:
                regs.pop(r_, None)
        # annotate constant argument registers
        for a in ("a0", "a1", "a2", "a3"):
            v = regs.get(a)
            if isinstance(v, tuple):
                note.append("%s=%s" % (a, v[1]))
            elif isinstance(v, int) and (0x403000 <= v < 0x4036F0):
                s = cstr(v)
                if s is not None:
                    note.append("%s=%r" % (a, s))
                elif v in names:
                    note.append("%s=<%s>" % (a, names[v]))
        if i.address in names:
            lines.append("")
            lines.append("; ---- %s ----" % names[i.address])
        lines.append("%08X:  %-7s %-30s %s" % (i.address, i.mnemonic, i.op_str, "  ; " + " ".join(note) if note else ""))
    return lines


out = []
out += dis(0x402530, 0x4025C8, "checksum16 @0x402530")
out += dis(0x4025C8, 0x4025C8 + 2496, "main @0x4025C8")
out += dis(0x400FB4, 0x400FB4 + 316, "find_mtd_by_name @0x400FB4")
Path(outp).write_text("\n".join(out) + "\n")
print("DT_MIPS_LOCAL_GOTNO", LOCAL_GOTNO, "DT_MIPS_GOTSYM", GOTSYM, "| lines:", len(out))
if len(sys.argv) > 3:
    Path(sys.argv[3]).write_text("\n".join(dis(0x401BE4, 0x401BE4 + 1272, "ParseHttpRequest @0x401BE4")) + "\n")
