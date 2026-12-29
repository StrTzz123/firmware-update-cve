#!/usr/bin/env python3
"""Annotated listing of the stripped ARM (non-PIE) CGI `ota-upgrade-cgi`.

usage: python -I annot_cgi.py <elf> <objdump -d output file> [vaddr_offset]

`llvm-objdump -d` output is piped in through the second argument. Every `ldr rX, [pc, #imm] @ ADDR`
is resolved: the word at ADDR is read from the ELF and, when it points into the file, the
C string or the 32-bit value is printed after the instruction.
"""
import struct
import sys
from pathlib import Path

elf = Path(sys.argv[1]).read_bytes()
listing = Path(sys.argv[2]).read_text(errors="replace").splitlines()
# program headers: map vaddr -> file offset
phoff = struct.unpack_from("<I", elf, 0x1C)[0]          # ELF32: e_phoff
phentsize, phnum = struct.unpack_from("<HH", elf, 0x2A)  # e_phentsize, e_phnum
segs = []
for i in range(phnum):
    p_type, p_offset, p_vaddr, _pa, p_filesz = struct.unpack_from("<8I", elf, phoff + i * phentsize)[:5]
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz))


def read(addr: int, n: int):
    for vaddr, off, size in segs:
        if vaddr <= addr < vaddr + size:
            return elf[off + addr - vaddr: off + addr - vaddr + n]
    return b""


def cstr(addr: int) -> str:
    data = read(addr, 200)
    s = data.split(b"\0")[0]
    if not s or any(c < 9 or c > 126 for c in s):
        return ""
    return s.decode()


for line in listing:
    note = ""
    if " @ 0x" in line and "ldr" in line:
        try:
            lit = int(line.split(" @ 0x")[1].split()[0], 16)
            word = struct.unpack("<I", read(lit, 4))[0]
            s = cstr(word)
            note = f"    ; ={word:#x}" + (f' "{s}"' if s else "")
        except Exception as e:  # noqa: BLE001
            note = f"    ; ? {e}"
    print(line + note)
