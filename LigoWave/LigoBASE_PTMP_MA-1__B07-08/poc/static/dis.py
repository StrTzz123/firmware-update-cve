"""ARM/Thumb disassembly helper for the stripped utilbox multi-call binary.

    python -I dis.py utilbox strings  <min> <max>        # printable strings inside a VA range
    python -I dis.py utilbox range   <start> <end>       # listing (auto ARM/Thumb by LSB of start)
    python -I dis.py utilbox xref    <str>               # VAs of literal pools holding the string VA
    python -I dis.py utilbox bytes   <start> <end>       # hex dump (virtual addresses)
    python -I dis.py utilbox find    <hexbytes>          # VAs of a byte pattern
    python -I dis.py utilbox plist  <start> <end>        # resolves literal pool words to strings

Addresses are virtual addresses of the stripped ELF (== file offsets for the first LOAD segment).
"""
import struct
import sys
from pathlib import Path

from capstone import Cs, CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB
from capstone.arm import ARM_OP_MEM, ARM_REG_PC
from elftools.elf.elffile import ELFFile


class Bin:
    def __init__(self, path):
        self.path = Path(path)
        self.data = self.path.read_bytes()
        elf = ELFFile(open(self.path, "rb"))
        self.segs = [(s["p_vaddr"], s["p_offset"], s["p_filesz"], s["p_memsz"]) for s in elf.iter_segments() if s["p_type"] == "PT_LOAD"]
        self.memsz = max(va + m for va, _, _, m in self.segs)
        self.image = bytearray(self.memsz)
        for va, off, fsz, _ in self.segs:
            self.image[va:va + fsz] = self.data[off:off + fsz]

    def va2off(self, va):
        for v, o, fsz, _ in self.segs:
            if v <= va < v + fsz:
                return va - v + o
        raise ValueError(hex(va))

    def u32(self, va):
        return struct.unpack_from("<I", self.image, va)[0]

    def cstr(self, va, maxlen=120):
        if va < 0x1000 or va >= self.memsz:
            return None
        end = self.image.find(b"\0", va, va + maxlen)
        if end < 0:
            return None
        raw = bytes(self.image[va:end])
        if not raw or any((c < 0x20 or c > 0x7E) and c not in (9, 10, 13) for c in raw):
            return None
        return raw.decode("ascii")


def main():
    b = Bin(sys.argv[1])
    cmd = sys.argv[2]
    if cmd == "range":
        start, end = int(sys.argv[3], 0), int(sys.argv[4], 0)
        thumb = bool(start & 1)
        start &= ~1
        md = Cs(CS_ARCH_ARM, CS_MODE_THUMB if thumb else CS_MODE_ARM)
        md.detail = True
        out = []
        pending = None  # (reg, strva) waiting for an add rd, pc, #imm
        for ins in md.disasm(bytes(b.image[start:end]), start):
            note = ""
            ops = ins.operands
            # ldr rX, [pc, #imm] -> literal word
            if ins.mnemonic.startswith("ldr") and len(ops) == 2 and ops[1].type == ARM_OP_MEM and ops[1].mem.base == ARM_REG_PC:
                pc = (ins.address + (4 if thumb else 8)) & ~3
                lit_va = pc + ops[1].mem.disp
                if lit_va + 4 <= b.memsz:
                    w = b.u32(lit_va)
                    s = b.cstr(w)
                    note = f"; [0x{lit_va:x}] = 0x{w:08x}" + (f' -> "{s}"' if s else "")
            elif ins.mnemonic.startswith("add") and len(ops) == 3 and ops[2].type == ARM_OP_MEM and ops[2].mem.base == ARM_REG_PC:
                pc = (ins.address + (4 if thumb else 8)) & ~3
                tgt = pc + ops[2].mem.disp
                s = b.cstr(tgt)
                note = f"; -> 0x{tgt:x}" + (f' "{s}"' if s else "")
            raw = bytes(b.image[ins.address:ins.address + ins.size]).hex()
            out.append(f"{ins.address:6x}: {raw:<8} {ins.mnemonic:<8} {ins.op_str}{note}")
        print("\n".join(out))
    elif cmd == "strings":
        lo, hi = int(sys.argv[3], 0), int(sys.argv[4], 0)
        cur, cur_va = b"", None
        for va in range(lo, min(hi, b.memsz)):
            c = b.image[va]
            if 0x20 <= c <= 0x7E:
                if cur_va is None:
                    cur_va = va
                cur += bytes([c])
            else:
                if len(cur) >= 4:
                    print(f"{cur_va:6x}: {cur.decode('ascii')}")
                cur, cur_va = b"", None
    elif cmd == "xref":
        needle = sys.argv[3].encode()
        va = b.image.find(needle)
        if va < 0:
            sys.exit("string not found")
        while va >= 0:
            pat = struct.pack("<I", va)
            pos = b.image.find(pat)
            hits = []
            while pos >= 0:
                hits.append(pos)
                pos = b.image.find(pat, pos + 1)
            print(f'"{needle.decode()}" @ 0x{va:x}  literal-pool refs: ' + ", ".join(f"0x{h:x}" for h in hits))
            va = b.image.find(needle, va + 1)
    elif cmd == "bytes":
        start, end = int(sys.argv[3], 0), int(sys.argv[4], 0)
        for va in range(start, end, 16):
            chunk = bytes(b.image[va:va + 16])
            print(f"{va:6x}: {chunk.hex(' ')}  {''.join(chr(c) if 0x20 <= c <= 0x7e else '.' for c in chunk)}")
    elif cmd == "find":
        pat = bytes.fromhex(sys.argv[3])
        pos = b.image.find(pat)
        while pos >= 0:
            print(f"0x{pos:x}")
            pos = b.image.find(pat, pos + 1)
    elif cmd == "plist":
        start, end = int(sys.argv[3], 0), int(sys.argv[4], 0)
        for va in range(start & ~3, end, 4):
            w = b.u32(va)
            s = b.cstr(w)
            print(f"0x{va:6x}: 0x{w:08x}" + (f'  "{s}"' if s else ""))
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
