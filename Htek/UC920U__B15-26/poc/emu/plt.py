#!/usr/bin/env python3
"""Map PLT stub addresses of /usr/bin/voip to imported symbol names and find C strings.

  python plt.py <voip> names <addr_hex> [<addr_hex> ...]
  python plt.py <voip> strings <substr> [<substr> ...]      (case-insensitive substring search)
"""
import struct
import sys


class Elf:
    def __init__(self, path):
        self.buf = open(path, "rb").read()
        b = self.buf
        self.phoff, self.shoff = struct.unpack_from("<II", b, 0x1C)
        self.phentsize, self.phnum, self.shentsize, self.shnum, self.shstrndx = struct.unpack_from("<HHHHH", b, 0x2A)
        self.sections = [struct.unpack_from("<10I", b, self.shoff + i * self.shentsize) for i in range(self.shnum)]
        shstr = self.sections[self.shstrndx]
        self.names = {}
        for i, s in enumerate(self.sections):
            n = b[shstr[4] + s[0]: b.index(b"\0", shstr[4] + s[0])].decode()
            self.names[n] = i
        dynsym = self.sections[self.names[".dynsym"]]
        dynstr = self.sections[self.names[".dynstr"]]
        self.symtab = []
        for off in range(dynsym[4], dynsym[4] + dynsym[5], dynsym[9] or 16):
            nm, val, size, info, other, shndx = struct.unpack_from("<IIIBBH", b, off)
            end = b.index(b"\0", dynstr[4] + nm)
            self.symtab.append((b[dynstr[4] + nm:end].decode("latin1"), val, size, info))

    def relocs(self, sec):
        s = self.sections[self.names[sec]]
        out = []
        for off in range(s[4], s[4] + s[5], s[9] or 8):
            r_off, r_info = struct.unpack_from("<II", self.buf, off)
            out.append((r_off, r_info & 0xFF, r_info >> 8))   # R_ARM_JUMP_SLOT = 22
        return out

    def dynsyms(self):
        return {i: self.sym(i) for i in range(len(self.symtab))}

    def sym(self, i):
        return self.symtab[i][0] if i < len(self.symtab) else f"sym{i}"


def main():
    e = Elf(sys.argv[1])
    if sys.argv[2] == "names":
        plt = e.sections[e.names[".plt"]]
        base, plt0 = plt[3], 20
        ent = 12
        relocs = [r for r in e.relocs(".rel.plt") if r[1] == 22]
        got2sym = {r[0]: e.sym(r[2]) for r in relocs}
        for a in sys.argv[3:]:
            v = int(a, 16)
            if v < plt[3] or v >= plt[3] + plt[5]:
                # ordinary function: report section + look for it in dynsym (exported)
                sec = next((n for n, i in e.names.items() if i < len(e.sections) and e.sections[i][3] <= v < e.sections[i][3] + e.sections[i][5] and e.sections[i][1] != 8), None)
                exp = [s[0] for s in e.symtab if s[1] == v]
                print(f"0x{v:06x}: internal function in {sec}" + (f" exported as {exp}" if exp else ""))
                continue
            idx, rem = divmod(v - base - plt0, ent)
            # ARM PLT: add ip, pc, #..; add ip, ip, #..; ldr pc, [ip, #..]!  -> decode GOT slot from the stub
            f = v - 0x10000
            w1, w2, w3 = struct.unpack_from("<III", e.buf, f)
            ip = (v + 8) + (((w1 >> 4) & 0xFF) << (24 - ((w1 >> 8) & 0xF) * 2 % 32) if (w1 >> 8) & 0xF else 0) if False else None
            got = plt0 and None
            # simpler: use index order
            name = e.sym(relocs[idx][2]) if idx < len(relocs) else "?"
            print(f"0x{v:06x}: PLT#{idx} -> {name}")
    elif sys.argv[2] == "strings":
        b = e.buf
        for sub in sys.argv[3:]:
            low = sub.lower().encode()
            i, n = 0, 0
            while True:
                i = b.find(low, i)
                if i < 0 or n >= 40:
                    break
                s0 = b.rfind(b"\0", 0, i) + 1
                s1 = b.index(b"\0", i)
                s = b[s0:s1]
                if 0 < i - s0 < 200 and all(32 <= c < 127 or c in (9, 10) for c in s):
                    print(f"0x{s0 + 0x10000:06x} (file 0x{s0:06x}) [{s0 >> 20:x}]: {s.decode()!r}")
                    n += 1
                i = s1 + 1 if s1 >= i else i + 1


if __name__ == "__main__":
    main()
