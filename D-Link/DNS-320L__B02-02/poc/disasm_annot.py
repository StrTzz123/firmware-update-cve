#!/usr/bin/env python3
"""Annotate `llvm-objdump -d` output of a fixed-address (non-PIE) ARM ELF.

For every `ldr rX, [pc, #imm]  @ 0xADDR` the literal word at 0xADDR is shown; if the word
points into the file it is printed as the C string found there.  PC-relative `add rX, pc, #imm`
instructions are resolved the same way.

usage: disasm_annot.py <elf> <start-hex> <end-hex>
"""
import re
import subprocess
import sys


def main():
    path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    data = open(path, "rb").read()
    # Program headers: vaddr -> file offset (the image is loaded at its vaddrs).
    phoff = int.from_bytes(data[28:32], "little")
    phentsize, phnum = int.from_bytes(data[42:44], "little"), int.from_bytes(data[44:46], "little")
    segs = []
    for i in range(phnum):
        p = data[phoff + i * phentsize:phoff + (i + 1) * phentsize]
        p_offset, p_vaddr = int.from_bytes(p[4:8], "little"), int.from_bytes(p[8:12], "little")
        p_filesz = int.from_bytes(p[16:20], "little")
        segs.append((p_vaddr, p_filesz, p_offset))

    def off(va):
        for v, sz, o in segs:
            if v <= va < v + sz:
                return va - v + o
        return None

    def word(va):
        o = off(va)
        return int.from_bytes(data[o:o + 4], "little") if o is not None else None

    def cstr(va):
        o = off(va)
        if o is None:
            return None
        e = data.find(b"\x00", o)
        s = data[o:e]
        return s if 0 < len(s) < 200 and all(32 <= c < 127 or c in (9, 10) for c in s) else None

    out = subprocess.run(["llvm-objdump", "-d", "--no-show-raw-insn", "--print-imm-hex",
                          "--start-address=0x%x" % start, "--stop-address=0x%x" % end, path],
                         capture_output=True, text=True).stdout
    lit = re.compile(r"^\s*([0-9a-f]+):\s+(ldr\s+\S+,\s+\[pc,.*@\s+)(0x[0-9a-f]+)")
    add = re.compile(r"^\s*([0-9a-f]+):\s+add\s+(r\d+|lr),\s*pc,\s+#(0x[0-9a-f]+|\d+)")
    for line in out.splitlines():
        note = ""
        m = lit.match(line)
        if m:
            va = int(m.group(3), 16)
            w = word(va)
            if w is not None:
                note = "  ; [0x%x]=0x%08x" % (va, w)
                s = cstr(w)
                if s is not None:
                    note += " -> %r" % s
                elif not line.rstrip().endswith(m.group(3)):
                    pass
                line = line[: line.index("@ 0x")] + line[line.index("@ 0x"):].rstrip()
        else:
            m = add.match(line)
            if m:
                va = int(m.group(1), 16) + 8 + int(m.group(3), 0)
                s = cstr(va)
                if s is not None:
                    note = "  ; =0x%x -> %r" % (va, s)
        print(line + note)


if __name__ == "__main__":
    main()
