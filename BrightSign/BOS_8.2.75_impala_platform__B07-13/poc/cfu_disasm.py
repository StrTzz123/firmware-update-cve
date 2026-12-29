#!/usr/bin/env python3
"""Re-verify the B07-13 evidence in the unmodified vendor /usr/bin/check-for-update (ARM Thumb).

usage: cfu_disasm.py <elf> region <vaddr_start_hex> <vaddr_end_hex>
       cfu_disasm.py <elf> xref <string>          # find 'movw/movt' (Thumb-2) literal references to a C string
       cfu_disasm.py <elf> str <vaddr_hex>        # C string at a virtual address

The ELF is ET_EXEC with its first PT_LOAD at file offset 0 / vaddr 0x8000, so file offset = vaddr - 0x8000.
"""
import struct, sys

VADDR_BIAS = 0x8000


def load(path):
    with open(path, "rb") as f:
        return f.read()


def region(blob, start, end):
    from capstone import Cs, CS_ARCH_ARM, CS_MODE_THUMB, CS_MODE_LITTLE_ENDIAN
    md = Cs(CS_ARCH_ARM, CS_MODE_THUMB | CS_MODE_LITTLE_ENDIAN)
    code = blob[start - VADDR_BIAS:end - VADDR_BIAS]
    out = []
    for ins in md.disasm(code, start):
        out.append("%08x  %-10s %s" % (ins.address, ins.mnemonic, ins.op_str))
    return out


def cstr(blob, vaddr):
    off = vaddr - VADDR_BIAS
    end = blob.index(b"\0", off)
    return blob[off:end].decode("latin1")


def xrefs(blob, text_start, text_end, target):
    """Thumb-2 'movw rD,#lo16' + 'movt rD,#hi16' pairs materialising `target` (movt may follow
    a few instructions later, as the compiler interleaves two literal builds)."""
    hits = []
    lo, hi = target & 0xFFFF, target >> 16
    n = text_end - text_start
    pend = []  # (vaddr, rd, lo)
    i = 0
    while i + 4 <= n:
        w1, w2 = struct.unpack_from("<HH", blob, text_start - VADDR_BIAS + i)
        if (w1 & 0xFBF0) in (0xF240, 0xF2C0) and (w2 & 0x8000) == 0:
            rd = w2 & 7
            imm = (w1 & 0xF) << 12 | ((w2 >> 12) & 7) << 8 | (w2 & 0xFF)   # imm:i:imm3:imm8
            if (w1 & 0x0400) == 0:   # movw
                pend.append((text_start + i, rd, imm))
            else:                    # movt
                for v, r, l in list(pend):
                    if r == rd and text_start + i - v <= 64:
                        pend.remove((v, r, l))
                        if l == lo and imm == hi:
                            hits.append(v)
        i += 2
    return hits


def main():
    blob = load(sys.argv[1])
    what = sys.argv[2]
    if what == "region":
        print("\n".join(region(blob, int(sys.argv[3], 16), int(sys.argv[4], 16))))
    elif what == "str":
        print(cstr(blob, int(sys.argv[3], 16)))
    elif what == "xref":
        target = int(sys.argv[3], 16)
        for h in xrefs(blob, 0x8000 + 0x174 + 0x170, 0x3bed8, target):
            print("literal ref at vaddr 0x%x (file off 0x%x)" % (h, h - VADDR_BIAS))
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
