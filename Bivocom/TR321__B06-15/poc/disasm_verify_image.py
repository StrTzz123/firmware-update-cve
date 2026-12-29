#!/usr/bin/env python3
"""B06-15 - MIPS32 LE listing of a stripped, section-less vendor ELF (usr/sbin/verify_image).

Prints the address range given on the command line with function names for the PLT stubs (resolved
through DT_JMPREL) and the string arguments of lui/addiu pairs.

usage: disasm_verify_image.py <elf> <start-va> <end-va>
needs capstone (present in the iotverify conda env)
"""
import struct
import sys


def segments(data):
    e_phoff, e_phentsize, e_phnum = struct.unpack_from('<I', data, 28)[0], struct.unpack_from('<H', data, 42)[0], struct.unpack_from('<H', data, 44)[0]
    segs = []
    for i in range(e_phnum):
        p_type, p_offset, p_vaddr, _, p_filesz, _, p_flags, _ = struct.unpack_from('<IIIIIIII', data, e_phoff + i * e_phentsize)
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz))
    return segs


def off(data, va):
    for v, o, sz in segments(data):
        if v <= va < v + sz:
            return o + va - v
    raise SystemExit('va 0x%x not mapped' % va)


def cstr(data, va):
    o = off(data, va)
    end = data.index(b'\0', o)
    return data[o:end].decode('latin1')


def plt_names(data):
    """map PLT stub address -> imported symbol name via .rel.plt (DT_JMPREL) and the GOT."""
    e_phoff, e_phentsize, e_phnum = struct.unpack_from('<I', data, 28)[0], struct.unpack_from('<H', data, 42)[0], struct.unpack_from('<H', data, 44)[0]
    dyn = next(struct.unpack_from('<IIII', data, e_phoff + i * e_phentsize)[2] for i in range(e_phnum)
               if struct.unpack_from('<I', data, e_phoff + i * e_phentsize)[0] == 2)   # PT_DYNAMIC vaddr
    d = off(data, dyn)
    tags = {}
    i = d
    while True:
        tag, val = struct.unpack_from('<Ii', data, i)
        if tag == 0:
            break
        tags.setdefault(tag, val)
        i += 8
    jmprel, pltrelsz, symtab, strtab = tags[23], tags[2], tags[6], tags[5]
    names = {}
    for k in range(pltrelsz // 8):
        r_offset, r_info = struct.unpack_from('<II', data, off(data, jmprel) + k * 8)
        sym = struct.unpack_from('<IIIBBH', data, off(data, symtab) + (r_info >> 8) * 16)
        names[r_offset] = cstr(data, strtab + sym[0])
    # classic MIPS PLT stubs: lui $t7,hi ; lw $t9,lo($t7) ; jr $t9 ; addiu $t8,$t7,lo  ->  GOT slot = symbol
    stubs = {}
    for v, o, sz in segments(data):
        if not (o == 0 or v == min(x[0] for x in segments(data))):      # executable segment (first LOAD)
            continue
        for i in range(o, o + sz - 15, 4):
            w = struct.unpack_from('<I', data, i)[0]
            if w & 0xFFFF0000 != 0x3C0F0000:                             # lui $t7, imm
                continue
            w1, w2, w3 = struct.unpack_from('<III', data, i + 4)
            if w1 & 0xFFFF0000 != 0x8DF90000 or w2 != 0x03200008:          # lw $t9, off($t7) ; jr $t9
                continue
            hi, lo = (w & 0xFFFF) << 16, w1 & 0xFFFF
            got_va = (hi + (lo if lo < 0x8000 else lo - 0x10000)) & 0xFFFFFFFF
            if got_va in names:
                stubs[v + (i - o)] = names[got_va]
    return stubs


def main():
    from capstone import Cs, CS_ARCH_MIPS, CS_MODE_MIPS32, CS_MODE_LITTLE_ENDIAN
    data = open(sys.argv[1], 'rb').read()
    start, end = int(sys.argv[2], 16), int(sys.argv[3], 16)
    got = plt_names(data)
    md = Cs(CS_ARCH_MIPS, CS_MODE_MIPS32 | CS_MODE_LITTLE_ENDIAN)
    regs_hi = {}
    text = ''
    for ins in md.disasm(data[off(data, start):off(data, end)], start):
        note = ''
        op = ins.op_str
        if ins.mnemonic == 'lui':
            r, imm = op.split(', ')
            regs_hi[r.split('$')[1]] = int(imm, 16) << 16
        elif ins.mnemonic in ('jal', 'j') and '0x' in op:
            target = int(op.split(',')[0], 16)
            if target in got:
                note = '  ; <%s@plt>' % got[target]
        elif ins.mnemonic == 'addiu' and op.count(',') == 2 and '(' not in op:
            dst, src, imm_s = [x.strip() for x in op.split(',')]
            imm = int(imm_s, 16) if imm_s.startswith(('0x', '-0x')) else int(imm_s)
            if src[1:] in regs_hi:
                addr = (regs_hi[src[1:]] + imm) & 0xFFFFFFFF
                try:
                    if 0x400000 <= addr < 0x410000 and 0x20 <= data[off(data, addr)] < 0x7f:
                        txt = cstr(data, addr)
                        if txt and all(32 <= ord(c) < 127 or c in '\n\t' for c in txt):
                            note = '  ; "%s"' % txt.replace('\n', '\\n').replace('\t', '\\t')
                except Exception:
                    pass
        elif ins.mnemonic in ('addiu', 'lw', 'sw', 'lbu', 'lhu', 'lb', 'sb') and '($' in op:
            r, rest = [x.strip() for x in op.split(',', 1)]
            mem = rest[rest.index('(') + 1:-1]
            imm_s = rest[:rest.index('(')]
            imm = int(imm_s, 16) if imm_s else 0
            if mem in regs_hi:
                addr = (regs_hi[mem] + (imm if imm < 0x8000 else imm - 0x10000)) & 0xFFFFFFFF
                if addr in got:
                    note = '  ; <%s@got / plt>' % got[addr]
                elif ins.mnemonic in ('addiu',):
                    try:
                        if 0x400000 <= addr < 0x410000 and data[off(data, addr)] not in (0,):
                            s = cstr(data, addr)
                            if s and all(32 <= ord(c) < 127 or c in '\n\t' for c in s):
                                note = '  ; "%s"' % s.replace('\n', '\\n').replace('\t', '\\t')
                    except Exception:
                        pass
                elif ins.mnemonic in ('lw', 'lbu', 'lb', 'sw', 'sb'):
                    note = note or '  ; 0x%08x' % addr
        print('%08x:  %08x  %-8s %-36s%s' % (ins.address, int.from_bytes(ins.bytes, 'little'), ins.mnemonic, op, note))


if __name__ == '__main__':
    main()
