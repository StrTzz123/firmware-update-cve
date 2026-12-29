#!/usr/bin/env python3
"""Annotated Go (riscv64) function listing for the NanoKVM-Server binary.

Combines llvm-objdump (raw disassembly, Go 1.23's own objdump has no riscv64
support), `go tool addr2line` (file:line from the embedded pclntab) and a
resolver for Go's PC-relative string loads (auipc/addi pairs), so that the
listing shows which literal each call site uses.

usage: godis.py <elf> <out.txt> <regex-for-symbols> [full]
Without "full" only control-flow / string / interesting lines are kept.
"""
import re
import subprocess
import sys
from pathlib import Path

elf, out, pat = sys.argv[1], Path(sys.argv[2]), sys.argv[3]
full = len(sys.argv) > 4 and sys.argv[4] == "full"
nm = subprocess.run(["go", "tool", "nm", elf], capture_output=True, text=True).stdout
syms = []
for line in nm.splitlines():
    p = line.split()
    if len(p) == 3 and p[1] in "Tt" and re.search(pat, p[2]):
        syms.append((int(p[0], 16), p[2]))
syms.sort()
print(len(syms), "symbols")
blob = Path(elf).read_bytes()


def vaddr_to_off(va):
    # parse program headers (ELF64 LE)
    import struct
    phoff = struct.unpack_from("<Q", blob, 0x20)[0]
    phentsize, phnum = struct.unpack_from("<HH", blob, 0x36)
    for i in range(phnum):
        t, fl, off, v, pa, fsz, msz, al = struct.unpack_from("<IIQQQQQQ", blob, phoff + i * phentsize)
        if t == 1 and v <= va < v + fsz:
            return va - v + off
    return None


def cstr(va, n=90):
    off = vaddr_to_off(va)
    if off is None:
        return None
    raw = blob[off:off + n]
    txt = re.sub(rb"[^\x20-\x7e]", b".", raw).decode()
    return txt


lines_out = []
for i, (addr, name) in enumerate(syms):
    end = syms[i + 1][0] if i + 1 < len(syms) else addr + 0x4000
    cmd = ["llvm-objdump", "-d", "--no-show-raw-insn", "-M", "no-aliases",
           f"--start-address=0x{addr:x}", f"--stop-address=0x{end:x}", elf]
    dis = subprocess.run(cmd, capture_output=True, text=True).stdout.splitlines()
    ins = []
    for l in dis:
        m = re.match(r"\s*([0-9a-f]+):\s+(.*)$", l)
        if m:
            ins.append((int(m.group(1), 16), m.group(2).strip()))
    if not ins:
        continue
    addrs = "\n".join(hex(a) for a, _ in ins)
    a2l = subprocess.run(["go", "tool", "addr2line", elf], input=addrs, capture_output=True, text=True).stdout.splitlines()
    lines_out.append(f"\n==== {name}  0x{addr:x}-0x{end:x} ({len(ins)} insns) ====")
    regval = {}
    for k, ((a, t), src) in enumerate(zip(ins, a2l)):
        m = re.match(r"auipc\s+(\w+),\s*(-?0x[0-9a-f]+|-?\d+)", t)
        note = ""
        if m:
            regval[m.group(1)] = a + (int(m.group(2), 0) << 12)
        m2 = re.match(r"addi\s+(\w+),\s*(\w+),\s*(-?0x[0-9a-f]+|-?\d+)$", t)
        if m2 and m2.group(1) == m2.group(2) and m2.group(2) in regval:
            va = regval[m2.group(2)] + int(m2.group(3), 0)
            regval[m2.group(1)] = va
            s = cstr(va)
            if s and re.match(r"[ -~]{4,}", s):
                note = f"   ; @0x{va:x} \"{s[:70]}\""
        m3 = re.match(r"(?:li|addi)\s+(a\d|t\d),\s*(?:zero|x0|),?\s*(\d+)$", t)
        # resolve target symbol for calls/branches
        m4 = re.search(r"\b(?:jal|j|b\w+|tail|call|jr)\b.*?\s(?:0x)?([0-9a-f]{5,})\s*<([^>]+)>", t)
        if m4:
            note += f"   -> {m4.group(2)}"
        keep = full or bool(note) or re.search(r"\b(jal|j|beq|bne|blt|bge|bltu|bgeu|tail|ret|ecall|unimp)\b", t) or re.search(r"\bli\s+a\d,\s*\d+", t)
        if keep:
            loc = src.split(" ", 1)[1] if " " in src else src
            lines_out.append(f"  {a:8x}  {loc:<46} {t}{note}")
out.write_text("\n".join(lines_out) + "\n")
print("wrote", out, len(lines_out), "lines")
