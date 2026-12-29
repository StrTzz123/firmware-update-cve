#!/usr/bin/env python3
"""Annotated ARM (A32, little-endian) disassembly of the flat RT-Thread application
(`rtthread.bin`, linked at 0xA0000000) of Swann NHD-876 firmware B07-10.

The image has no symbols, so this helps reading it: every `ldr rX, [pc, #imm]`
literal is resolved to its value, and when the value is an address inside the
image it is shown together with the C string or the instruction stored there.
Call targets (`bl`) are followed by the name of the closest preceding string
containing a function-like identifier, which is how the vendor logs its
function names (`[%s, line:%d]` uses __FUNCTION__).

Usage:  python3 -I disasm.py <rtthread.bin> <start_va> <end_va> [--raw]
        addresses may be given as 0xNNNNNNNN or raw file offsets (0xNNNNNN).
"""
import bisect
import re
import sys

from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_LITTLE_ENDIAN, Cs

BASE = 0xA0000000


class Image:
    def __init__(self, path):
        self.b = open(path, "rb").read()
        self.md = Cs(CS_ARCH_ARM, CS_MODE_ARM | CS_MODE_LITTLE_ENDIAN)
        # (address, identifier) pairs: identifiers that look like function names used by __FUNCTION__ logging
        self.names = {}
        self.funcs = []
        for m in re.finditer(rb"(?<![\w/.-])([A-Za-z_][A-Za-z0-9_]{3,60})\x00", self.b):
            self.names[BASE + m.start(1)] = m.group(1).decode()
        self.funcs = sorted(self.names)

    def cstr(self, va, maxlen=110):
        off = va - BASE
        if not 0 <= off < len(self.b):
            return None
        e = self.b.find(b"\0", off, off + maxlen)
        if e < 0:
            return None
        s = self.b[off:e]
        if not s or any(c < 0x20 and c not in (9, 10, 13, 27) for c in s):
            return None
        return s.decode("latin1").replace("\n", "\\n").replace("\r", "\\r").replace("\x1b", "\\e")

    def word(self, va):
        off = va - BASE
        if 0 <= off <= len(self.b) - 4:
            return int.from_bytes(self.b[off:off + 4], "little")
        return None

    def nearest(self, va):
        """nearest identifier string at or before va (vendors log __FUNCTION__ from a pool)"""
        i = bisect.bisect_right(self.funcs, va) - 1
        for j in range(i, max(-1, i - 6), -1):
            a = self.funcs[j]
            if va - a < 0x400:
                return self.names[a]
        return None

    def load(self, start, end):
        out = []
        for ins in self.md.disasm(self.b[start - BASE:end - BASE], start):
            line = "%08x  %-8s %s %s" % (ins.address, ins.mnemonic, ins.op_str, "")
            note = ""
            m = re.match(r"(?:pc, \[(\w+), #(-?\w+)\]|(\w+), \[pc, #(-?\w+)\])", ins.op_str)
            m2 = re.match(r"(\w+), \[pc, #(-?\w+)", ins.op_str)
            if m2 and ins.mnemonic.startswith("ldr") and not ins.mnemonic.startswith("ldrb"):
                addr = ins.address + 8 + int(m2.group(2), 0)
                w = self.word(addr)
                if w is not None:
                    note = "; [%08x]=%08x" % (addr, w)
                    s = self.cstr(w)
                    if s is not None and (ins.address & 3) == (addr & 3):
                        note += ' -> "%s"' % s
                    elif BASE <= w < BASE + len(self.b):
                        try:
                            i2 = next(self.md.disasm(self.b[w - BASE:w - BASE + 4], w))
                            note += " -> %s %s" % (i2.mnemonic, i2.op_str)
                        except StopIteration:
                            pass
            if ins.mnemonic in ("bl", "blx") and ins.op_str.startswith("#"):
                t = int(ins.op_str[1:], 0)
                n = self.nearest(t)
                s = self.cstr(t)
                if s:
                    note = '; "%s"' % s
                elif n:
                    note = "; %s?" % n
            out.append("%s  %s" % (line, note) if note else line)
        return out


def main():
    img = Image(sys.argv[1])

    def va(s):
        v = int(s, 0)
        return v if v >= BASE else BASE + v
    start, end = va(sys.argv[2]), va(sys.argv[3])
    for line in img.load(start, end):
        print(line)


if __name__ == "__main__":
    main()
