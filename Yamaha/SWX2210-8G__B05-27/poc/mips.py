"""Helpers for reading the SWX2210-8G application image (Nucleus PLUS, MIPS32 big-endian).

Runtime VA of a byte = 0x80000000 + its file offset in app.bin (established by the vendor code:
`lui $s0,0x8062; addiu $s0,-0x3c84` -> 0x8061c37c, which is the string "admin" at app.bin+0x61c37c).
"""
import re
import struct

import capstone as cs

BASE = 0x80000000
_dis = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)


class Image:
    def __init__(self, path):
        with open(path, "rb") as f:
            self.data = f.read()

    def off(self, va):
        o = va - BASE
        assert 0 <= o < len(self.data), hex(va)
        return o

    def bytes(self, va, n):
        o = self.off(va)
        return self.data[o:o + n]

    def u32(self, va):
        return struct.unpack_from(">I", self.data, self.off(va))[0]

    def u16(self, va):
        return struct.unpack_from(">H", self.data, self.off(va))[0]

    def cstr(self, va, maxlen=200):
        o = self.off(va)
        e = self.data.find(b"\0", o, o + maxlen)
        return self.data[o:(e if e >= 0 else o + maxlen)]

    def find(self, needle):
        return [m.start() for m in re.finditer(re.escape(needle), self.data)]

    def disasm(self, lo, hi):
        out = []
        for i in _dis.disasm(self.bytes(lo, hi - lo), lo):
            out.append(f"{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:9s} {i.op_str}")
        return out


def xrefs_hi_lo(data, target, base=BASE, window=48):
    """(lui address, completing instruction address) pairs that build `target`:
    `lui r,HI` followed within `window` bytes by `addiu r,r,LO` (LO sign-extended, HI includes the
    borrow) or `ori r,r,LO`."""
    hits = []
    lo16 = target & 0xFFFF
    hi_addiu = ((target >> 16) + (1 if lo16 & 0x8000 else 0)) & 0xFFFF
    hi_ori = (target >> 16) & 0xFFFF
    pending = {}
    for o in range(0, len(data) - 8, 4):
        w = struct.unpack_from(">I", data, o)[0]
        op = w >> 26
        rs, rt = (w >> 21) & 0x1F, (w >> 16) & 0x1F
        if op == 0x0F:                                           # lui rt, HI
            if (w & 0xFFFF) in (hi_addiu, hi_ori):
                pending[rt] = (w & 0xFFFF, o)
            continue
        for r in [r for r, p in pending.items() if o - p[1] > window]:
            del pending[r]
        if rs == rt and rt in pending and (w & 0xFFFF) == lo16:
            if (op == 0x09 and pending[rt][0] == hi_addiu) or (op == 0x0D and pending[rt][0] == hi_ori):
                hits.append((base + pending[rt][1], base + o))
    return hits
