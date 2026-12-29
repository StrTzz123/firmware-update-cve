#!/usr/bin/env python3
"""Small read-only helpers for the 67 MB dcnos ELF (ARMv7 BE8, unstripped).

Usage:
  python3 -I nos_lookup.py <nos.elf> str <vaddr> [<vaddr> ...]      print C strings at virtual addresses
  python3 -I nos_lookup.py <nos.elf> sym <regex>                      list function symbols matching a regex
  python3 -I nos_lookup.py <nos.elf> call <func>                      list BL callers of a function (ARM BL scan)
  python3 -I nos_lookup.py <nos.elf> dis <symname> [max]              capstone listing of one function
"""
import bisect
import re
import struct
import sys

path, cmd = sys.argv[1], sys.argv[2]
d = open(path, 'rb').read()
e_phoff, = struct.unpack_from('>I', d, 0x1c)
e_phentsize, e_phnum = struct.unpack_from('>HH', d, 0x2a)
segs = []
for i in range(e_phnum):
    p_type, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_flags, p_align = struct.unpack_from(
        '>8I', d, e_phoff + i * e_phentsize)
    if p_type == 1:
        segs.append((p_vaddr, p_offset, p_filesz, p_flags))


def v2o(v):
    for va, off, sz, fl in segs:
        if va <= v < va + sz:
            return off + v - va
    return None


e_shoff, = struct.unpack_from('>I', d, 0x20)
e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('>HHH', d, 0x2e)
shdrs = [struct.unpack_from('>10I', d, e_shoff + i * e_shentsize) for i in range(e_shnum)]
strtab_off = shdrs[e_shstrndx][4]
by_name = {}
for s in shdrs:
    if s[0]:
        by_name[d[strtab_off + s[0]:d.find(b'\0', strtab_off + s[0])].decode()] = s
syms = []
for sh in shdrs:
    if sh[1] == 2:
        st = shdrs[sh[6]]
        strdata = d[st[4]:st[4] + st[5]]
        for j in range(sh[5] // sh[9]):
            st_name, st_value, st_size, st_info, st_other, st_shndx = struct.unpack_from(
                '>IIIBBH', d, sh[4] + j * sh[9])
            name = strdata[st_name:strdata.find(b'\0', st_name)].decode('latin1')
            if name:
                syms.append((st_value, st_size, st_info & 0xf, name))


def cstr(v, maxlen=160):
    o = v2o(v)
    if o is None:
        return None
    s = d[o:d.find(b'\0', o)]
    if 0 < len(s) <= maxlen and all(9 <= c < 127 for c in s):
        return s.decode()
    return None


if cmd == 'str':
    for a in sys.argv[3:]:
        v = int(a, 16)
        print('%#x: %r  (file offset %#x)' % (v, cstr(v), v2o(v) or 0))
elif cmd == 'sym':
    rx = re.compile(sys.argv[3])
    for st_value, st_size, typ, name in sorted(syms):
        if rx.search(name):
            print('%08x %6d type=%d %s' % (st_value, st_size, typ, name))
elif cmd == 'call':
    target = next(s for s in syms if s[3] == sys.argv[3] and s[2] == 2)
    taddr, tsize = target[0], target[1]
    print('%s: vaddr %#x size %d' % (sys.argv[3], taddr, tsize))
    funcs = sorted((s[0], s[1], s[3]) for s in syms if s[2] == 2 and s[1])
    starts = [f[0] for f in funcs]

    def owner(addr):
        i = bisect.bisect_right(starts, addr) - 1
        while i >= 0:
            s0, sz, nm = funcs[i]
            if s0 <= addr < s0 + sz:
                return '%s+0x%x' % (nm, addr - s0)
            i -= 1
        return '?'
    n = 0
    for va, off, sz, fl in segs:
        if not fl & 1:
            continue
        for p in range(off, off + sz - 3, 4):
            w = d[p] | d[p + 1] << 8 | d[p + 2] << 16 | d[p + 3] << 24  # BE8: little-endian instructions
            if w >> 24 == 0xeb:
                imm = w & 0xffffff
                if imm & 0x800000:
                    imm -= 1 << 24
                src = va + (p - off)
                if src + 8 + imm * 4 == taddr:
                    print('  caller at %#x in %s' % (src, owner(src)))
                    n += 1
    print('  %d callers' % n)
elif cmd == 'dis':
    import capstone
    name = sys.argv[3]
    maxn = int(sys.argv[4]) if len(sys.argv) > 4 else 200
    st_value, st_size = next((s[0], s[1]) for s in syms if s[3] == name and s[2] == 2 and s[1])
    by_addr = {}
    for v, sz, typ, nm in syms:
        if v and typ == 2:
            by_addr.setdefault(v, nm)
    md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM | capstone.CS_MODE_LITTLE_ENDIAN)
    md.detail = True
    from capstone import arm
    print('%s: vaddr %#x size %d' % (name, st_value, st_size))
    for k, ins in enumerate(md.disasm(d[v2o(st_value):v2o(st_value) + st_size], st_value)):
        if k >= maxn:
            break
        ann = ''
        ops = ins.operands
        if ops and ops[0].type == arm.ARM_OP_IMM and ins.id in (arm.ARM_INS_BL, arm.ARM_INS_BLX):
            ann = '; -> %s' % by_addr.get(ops[0].imm, '')
        elif ins.id == arm.ARM_INS_MOVW:
            # report when movt+movw forms the address of a C string in the next instruction pair
            pass
        print('  %08x: %-8s %-36s%s' % (ins.address, ins.mnemonic, ins.op_str, ann))
