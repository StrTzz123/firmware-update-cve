#!/usr/bin/env python3
"""Annotated linear disassembly of the B12-22 VxWorks image (MIPS32 BE, o32).

Usage: python -I dis_annot.py <image.bin> <start_file_off> <end_file_off>
  - `lui rX,hi` + `addiu/ori rY,rX,lo` => shows the string / word at the formed address
  - `jal target` => target VA (file offset); prints a C string when the first argument of the
    call is a known string register (best effort)
Image is linked at VA 0x80004000 (file offset 0).
"""
import sys, struct
import capstone as cs

img = open(sys.argv[1], 'rb').read()
start, end = int(sys.argv[2], 16), int(sys.argv[3], 16)
BASE = 0x80004000
md = cs.Cs(cs.CS_ARCH_MIPS, cs.CS_MODE_MIPS32 | cs.CS_MODE_BIG_ENDIAN)


def cstr(va, maxlen=90):
    off = va - BASE
    if not (0 <= off < len(img)):
        return None
    e = img.find(b'\0', off, off + maxlen)
    if e <= off:
        return None
    b = img[off:e]
    if all(32 <= c < 127 or c in (9, 10) for c in b) and len(b) >= 1:      # 1-character strings too ("L", "O")
        return b.decode().replace('\n', '\\n')
    return None


reg_val = {}
for ins in md.disasm(img[start:end], BASE + start):
    note = ''
    w = int.from_bytes(ins.bytes, 'big')
    op = w >> 26
    rs, rt = (w >> 21) & 31, (w >> 16) & 31
    imm = w & 0xffff
    simm = imm - 0x10000 if imm >= 0x8000 else imm
    if op == 0x0f:                                   # lui
        reg_val[rt] = imm << 16
    elif op in (0x09, 0x0d, 0x23) and rs in reg_val and rt != 0:   # addiu/ori/lw with known base
        va = reg_val[rs] + simm
        if op == 0x09:
            reg_val[rt] = va
        elif op == 0x0d:
            reg_val[rt] = reg_val[rs] | imm
            va = reg_val[rt]
        s = cstr(va)
        if s is not None:
            note = f'   ; -> "{s}"'
        else:
            off = va - BASE
            if 0 <= off <= len(img) - 4:
                note = f'   ; -> [{va:#010x}] = {img[off:off + 4].hex()}'
        if op == 0x23:
            reg_val.pop(rt, None)
    elif op == 0x03 and (w & 0x3f) == 0x08:          # jr
        pass
    elif op == 0x03:                                 # other R-type
        if (w & 0x3f) == 0x21:                       # addu
            if rs in reg_val and rt in reg_val:
                reg_val[w & 31] = reg_val[rs] + reg_val[rt]
            else:
                reg_val.pop(w & 31, None)
        elif (w & 0x3f) in (0x25, 0x12):             # or movn ...
            reg_val.pop(w & 31, None)
    elif op == 0x02:                                 # j
        note = f'   ; jump to VA {((BASE + start) & 0xf0000000) | ((w & 0x3ffffff) << 2):#010x}'
    elif op == 0x03 and (w & 0x3f) == 0x09:          # jalr
        reg_val.pop(31, None)
    if op not in (0x0f, 0x09, 0x0d):
        reg_val.pop(rt, None) if op not in (0x23, 0x2b, 0x20, 0x28, 0x21, 0x24, 0x25, 0x29) else reg_val.pop(rt, None)
    reg_val.pop(1, None)
    reg_val.pop(31, None) if op == 0x03 else None
    print(f'{ins.address:08x}  {ins.bytes.hex()}  {ins.mnemonic:9s} {ins.op_str:<38s}{note}')
