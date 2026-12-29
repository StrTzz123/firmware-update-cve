#!/usr/bin/env python3
"""capstone disassembly helper for the stripped ARM32 daemon /usr/bin/voip.

  python disasm.py <voip> <vaddr_hex> <n_bytes> [arm|thumb]

Prints `vaddr  file-offset  bytes  mnemo operands` and resolves ARM literal-pool
words / PC-relative string references to the C strings they point at.
Addresses are virtual; file offset = vaddr - 0x10000 (first LOAD segment).
"""
import struct
import sys

import capstone
from capstone import CS_ARCH_ARM, CS_MODE_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN


def cstr(buf, off, limit=160):
    end = buf.find(b"\0", off)
    s = buf[off:end if end > 0 else off + limit]
    return s[:limit].decode("latin1")


def main():
    path, start, size = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 0)
    mode = CS_MODE_THUMB if len(sys.argv) > 4 and sys.argv[4] == "thumb" else CS_MODE_ARM
    buf = open(path, "rb").read()
    md = capstone.Cs(CS_ARCH_ARM, mode | CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    md.skipdata = True
    base, span = 0x10000, 0x7425EC          # first PT_LOAD: vaddr 0x10000, filesz 0x7425ec

    def v2f(v):
        return v - base if base <= v < base + span else None

    for ins in md.disasm(buf[start - base:start - base + size], start):
        note = ""
        # literal load: ldr rX, [pc, #imm]  -> show the word / string it fetches
        if ins.mnemonic.startswith("ldr") and "[pc" in ins.op_str:
            imm = ins.op_str.split("#")[-1].rstrip("]")
            try:
                pc = (ins.address + (4 if mode == CS_MODE_THUMB else 8)) & ~3
                lit = pc + int(imm, 0)
                f = v2f(lit)
                if f is not None:
                    w = struct.unpack_from("<I", buf, f)[0]
                    note = f"  ; [0x{lit:x}] = 0x{w:08x}"
                    sf = v2f(w)
                    if sf is not None and 0x20 <= buf[sf] < 0x7F:
                        note += f' -> "{cstr(buf, sf, 110)}"'
            except (ValueError, struct.error):
                pass
        if ins.mnemonic in ("add", "adr", "sub") and "pc" in ins.op_str:
            try:
                imm = int(ins.op_str.split("#")[-1], 0) * (1 if ins.mnemonic != "sub" else -1)
                pc = (ins.address + (4 if mode == CS_MODE_THUMB else 8)) & ~3
                t = pc + imm
                sf = v2f(t)
                if sf is not None and 0x20 <= buf[sf] < 0x7F:
                    note = f'  ; 0x{t:x} -> "{cstr(buf, sf, 110)}"'
            except (ValueError, IndexError):
                pass
        if ins.mnemonic in ("bl", "blx", "b", "b.w", "bl.w", "blx.w", "blxns") and ins.op_str.startswith("#"):
            t = int(ins.op_str[1:], 0)
            sf = v2f(t & ~1)
            if sf is not None and 0x20 <= buf[sf] < 0x7F:
                note = f'  ; -> "{cstr(buf, sf, 80)}"'
        raw = " ".join(f"{b:02x}" for b in ins.bytes)
        print(f"{ins.address:8x} {ins.address - base:8x}  {raw:<12} {ins.mnemonic:<8} {ins.op_str}{note}")


if __name__ == "__main__":
    main()
