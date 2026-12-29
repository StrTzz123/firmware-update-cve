#!/usr/bin/env python3
"""Capstone listing of selected functions of the vendor nos_console (ARMv7 BE8 ELF32 MSB).

Usage: python3 -I dis_nc.py <nos_console> <func1> [<func2> ...] [max_instr]
Prints "vaddr: word  mnemonic operands   ; annotation" for every instruction of the named functions.
Annotations: function symbols, PLT stub names (resolved through .rel.plt) and literal-pool loads
("ldr rX, [pc, #imm]" -> value, symbol name or C string).
"""
import struct
import sys

import capstone
from capstone import arm

path = sys.argv[1]
maxn = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 400
want = sys.argv[2:-1] if sys.argv[-1].isdigit() else sys.argv[2:]
d = open(path, 'rb').read()

e_phoff, = struct.unpack_from('>I', d, 0x1c)
e_phentsize, e_phnum = struct.unpack_from('>HH', d, 0x2a)
segs = []
for i in range(e_phnum):
    p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = struct.unpack_from(
        '>8I', d, e_phoff + i * e_phentsize)
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz))


def v2o(v):
    for va, off, sz in segs:
        if va <= v < va + sz:
            return off + v - va
    return None


e_shoff, = struct.unpack_from('>I', d, 0x20)
e_shentsize, e_shnum, _ = struct.unpack_from('>HHH', d, 0x2e)
shdrs = [struct.unpack_from('>10I', d, e_shoff + i * e_shentsize) for i in range(e_shnum)]
e_shstrndx, = struct.unpack_from('>H', d, 0x32)
strtab_off = shdrs[e_shstrndx][4]
by_name = {}
for s in shdrs:
    if s[0]:
        by_name[d[strtab_off + s[0]:d.find(b'\0', strtab_off + s[0])].decode()] = s
syms = {}
funcs = {}
for sh in shdrs:
    if sh[1] == 2:  # SYMTAB
        st = shdrs[sh[6]]
        strdata = d[st[4]:st[4] + st[5]]
        for j in range(sh[5] // sh[9]):
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(
                '>IIIBBH', d, sh[4] + j * sh[9])
            name = strdata[st_name:strdata.find(b'\0', st_name)].decode('latin1')
            if name and st_value:
                syms.setdefault(st_value, name)
                if st_info & 0xf == 2 and st_size:
                    funcs[name] = (st_value, st_size)
dynsym, dynstr, relplt = by_name['.dynsym'], by_name['.dynstr'], by_name['.rel.plt']
for i in range(relplt[5] // 8):
    r_offset, r_info = struct.unpack_from('>II', d, relplt[4] + i * 8)
    st_name, = struct.unpack_from('>I', d, dynsym[4] + (r_info >> 8) * 16)
    name = d[dynstr[4] + st_name:d.find(b'\0', dynstr[4] + st_name)].decode()
    syms[0x8b84 + 12 * i] = name + '@plt'
ro = by_name['.rodata']


def cstr(v):
    o = v2o(v)
    if o is None or not (ro[3] <= v < ro[3] + ro[5]):
        return None
    s = d[o:d.find(b'\0', o)]
    if 0 < len(s) <= 60 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


# BE8: instructions are stored little-endian while data is big-endian
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM | capstone.CS_MODE_LITTLE_ENDIAN)
md.detail = True
md.skipdata = False
R = arm
for fn in want:
    st_value, st_size = funcs[fn]
    print('%s:  (vaddr 0x%x, %d bytes, file offset 0x%x)' % (fn, st_value, st_size, v2o(st_value)))
    end = st_value + st_size
    cur = st_value
    while cur < end:
      code = d[v2o(cur):v2o(end)]
      stop = False
      for ins in md.disasm(code, cur):
        w, = struct.unpack_from('<I', d, v2o(ins.address))
        last = ins.address + 4
        if ins.address == 0x9300:  # "ldrls pc,[pc,r0,lsl #2]" of sig_ctrl: the table is data
            tbl = ((ins.address + 8) & ~3)
            ent = []
            for k in range(19):
                v, = struct.unpack_from('>I', d, v2o(tbl + 4 * k))
                ent.append('%d:%#x' % (k + 2, v))
            print('  %05x: %08x  (jump table of the instruction above: 19 BE words at 0x%x, index = signum-2)' % (
                ins.address, w, tbl))
            for k in range(0, 19, 6):
                print('  %05x: %s' % (tbl + 4 * k, ' '.join(ent[k:k + 6])))
            cur = tbl + 4 * 19
            stop = True
            break
        ann = ''
        ops = ins.operands
        if ins.id in (R.ARM_INS_BL, R.ARM_INS_BLX) and ops and ops[0].type == R.ARM_OP_IMM:
            t = ops[0].imm
            if t in syms:
                ann = '; -> %s' % syms[t]
        elif ins.id == R.ARM_INS_LDR and len(ops) == 2 and ops[1].type == R.ARM_OP_MEM \
                and ops[1].mem.base == R.ARM_REG_PC:
            addr = ((ins.address + 8) & ~3) + ops[1].mem.disp
            o = v2o(addr)
            if o is not None:
                val, = struct.unpack_from('>I', d, o)
                s = cstr(val)
                ann = '; [%#x]=%#x%s%s' % (addr, val, ' %s' % syms[val] if val in syms else '',
                                           ' "%s"' % s if s else '')
        elif ins.id in (R.ARM_INS_ADD, R.ARM_INS_SUB) and len(ops) == 3 and ops[1].type == R.ARM_OP_REG \
                and ops[1].reg == R.ARM_REG_PC:
            # add rD, pc, rM (rM loaded from the pool): compute only when the pool value is known
            pass
        print('  %05x: %08x  %-8s %-38s%s' % (ins.address, w, ins.mnemonic, ins.op_str, ann))
      if stop:
          continue
      if last >= end:
          break
      print('  %05x: <undecodable word, skipped>' % last)
      cur = last
    print()
