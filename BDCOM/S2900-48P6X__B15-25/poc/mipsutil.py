"""Small helpers for reading the BDCOM VxWorks flash image (MIPS32 BE, runtime = flash + 0x80010000)."""
import struct
import capstone as cs

BASE = 0x80010000
_dis = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)


class Image:
    def __init__(self, path):
        self.data = open(path, "rb").read()

    def off(self, va):
        o = va - BASE
        assert 0 <= o < len(self.data), hex(va)
        return o

    def bytes(self, va, n):
        o = self.off(va)
        return self.data[o:o + n]

    def u32(self, va):
        return struct.unpack_from(">I", self.data, self.off(va))[0]

    def cstr(self, va, maxlen=400):
        o = self.off(va)
        e = self.data.index(b"\0", o)
        return self.data[o:min(e, o + maxlen)]

    def disasm(self, lo, hi):
        return [f"{i.address:#010x}  {i.bytes.hex()}  {i.mnemonic:10s} {i.op_str}"
                for i in _dis.disasm(self.bytes(lo, hi - lo), lo)]

    def xrefs_hi_lo(self, target):
        """Find lui $r, HI ; (addiu|ori) $r, $r, LO pairs that build `target`."""
        hits = []
        hi16, lo16 = (target >> 16) & 0xFFFF, target & 0xFFFF
        code = self.data
        prev = {}
        for o in range(0, len(code) - 8, 4):
            w = struct.unpack_from(">I", code, o)[0]
            op = w >> 26
            if op == 0x0F and (w & 0xFFFF) == hi16:            # lui
                prev[(w >> 16) & 0x1F] = o
                continue
            rs = (w >> 21) & 0x1F
            rt = (w >> 16) & 0x1F
            if op == 0x09 and rs == rt and (w & 0xFFFF) == lo16 and rt in prev and o - prev[rt] <= 32:
                hits.append(prev[rt] + BASE)                   # addiu rt, rt, lo (signed)
            elif op == 0x0D and rs == rt and (w & 0xFFFF) == lo16 and rt in prev and o - prev[rt] <= 32:
                hits.append(prev[rt] + BASE)                   # ori rt, rt, lo
            elif rs == rt and rt in prev and o - prev[rt] > 32:
                pass
        return hits
