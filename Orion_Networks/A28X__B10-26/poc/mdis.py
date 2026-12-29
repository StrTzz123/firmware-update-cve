#!/usr/bin/env python3
"""B10-26: MIPS32 BE disassembly helper for the stripped libupgrade.so.1.1 (capstone + pyelftools).

usage: mdis.py <elf> <start_hex> <end_hex>
 - one instruction per line: address, word, mnemonic, operands
 - resolves `lw reg, off($gp)` GOT loads (MIPS o32 GOT layout: DT_MIPS_LOCAL_GOTNO / DT_MIPS_GOTSYM) to
   symbol names or local targets, lui/addiu and GOT+addiu pairs to .rodata strings, jal/jalr targets to names
"""
import struct
import sys
import capstone
import capstone.mips
from elftools.elf.elffile import ELFFile

# local (stripped) function addresses established in this analysis
LOCAL = {
    0x24be8: 'MD5Init_impl', 0x24e44: 'MD5File_impl', 0x25458: 'rpm_pkg_valid',
    0x2583c: 'rpm_decompress', 0x25dc0: 'rpm_check_lead_magic_from_path',
    0x29308: 'upgrade_check_cmpnt_uppolicy', 0x2a414: 'upgrade_write_mtd_kernel_or_rootfs_dev',
    0x2b7a8: 'get_sha1_from_file', 0x2bdec: 'write_bootfile_to_dev',
}


def main():
    elf_path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    elf = ELFFile(open(elf_path, 'rb'))
    segs = [(s['p_vaddr'], s['p_vaddr'] + s['p_filesz'], s['p_offset'])
            for s in elf.iter_segments() if s['p_type'] == 'PT_LOAD']

    def rd(va, n):
        for a, b, o in segs:
            if a <= va and va + n <= b:
                elf.stream.seek(va - a + o)
                return elf.stream.read(n)
        return None

    dyn = list(elf.get_section_by_name('.dynsym').iter_symbols())
    by_addr = {}
    for s in dyn:
        if s.name and s['st_value']:
            by_addr.setdefault(s['st_value'], s.name)
    tags = {}
    for t in elf.get_section_by_name('.dynamic').iter_tags():
        if isinstance(t.entry.d_val, int):
            tags[t.entry.d_tag] = t.entry.d_val
    got_sec = elf.get_section_by_name('.got')
    ga = got_sec['sh_addr']
    gd = got_sec.data()
    gp = ga + 0x7ff0
    local_gotno, gotsym = tags['DT_MIPS_LOCAL_GOTNO'], tags['DT_MIPS_GOTSYM']
    got_names = {}
    for i in range(len(gd) // 4):
        si = gotsym + i - local_gotno
        if 0 <= si < len(dyn) and dyn[si].name:
            got_names[ga + 4 * i] = dyn[si].name
    M = capstone.mips
    GP = M.MIPS_REG_GP

    def name_of(t):
        return by_addr.get(t) or LOCAL.get(t)

    def cstr(va, maxlen=100):
        b = rd(va, maxlen)
        if not b:
            return None
        e = b.find(b'\0')
        s0 = b[:e if e >= 0 else None]
        if 2 <= len(s0) <= 90 and all(32 <= c < 127 or c in (9, 10) for c in s0):
            return s0.decode()
        return None

    code = rd(start, end - start)
    md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_BIG_ENDIAN)
    md.detail = True
    md.skipdata = True
    hi, gpr = {}, {}
    for ins in md.disasm(code, start):
        if ins.mnemonic == '.byte':
            print(f'{ins.address:06x}: {ins.bytes.hex()}  <undecoded>')
            continue
        m, op, o = ins.mnemonic, ins.op_str, ins.operands
        note = ''
        if m == 'lui' and len(o) == 2:
            hi[o[0].reg] = o[1].imm << 16
        elif m in ('addiu', 'ori') and len(o) == 3 and o[2].type == M.MIPS_OP_IMM:
            src = o[1].reg
            imm = o[2].imm if m == 'addiu' else (o[2].imm & 0xffff)
            if src in hi:
                va = hi[src] + imm
                nm = name_of(va)
                s0 = cstr(va)
                note = f'  ; =0x{va:x}' + (f' {nm}' if nm else '') + (f' "{s0}"' if s0 else '')
            if src in gpr:
                va = (gpr[src] + imm) & 0xffffffff
                s0 = cstr(va)
                note = f'  ; -> 0x{va:x}' + (f' "{s0}"' if s0 else '')
        elif m == 'lw' and len(o) == 2 and o[1].type == M.MIPS_OP_MEM and o[1].mem.base == GP:
            slot = gp + o[1].mem.disp
            raw = rd(slot, 4)
            v = struct.unpack('>I', raw)[0] if raw else None
            nm = got_names.get(slot)
            tgt = name_of(v) if v is not None else None
            note = f'  ; GOT[{slot - gp:+#x}]' + (f'=0x{v:x}' if v is not None else '')
            note += f' {nm}' if nm else ''
            note += f' -> {tgt}' if tgt else ''
            if v is not None:
                gpr[o[0].reg] = v
        elif m == 'move' and len(o) == 2 and o[1].reg in gpr:
            gpr[o[0].reg] = gpr[o[1].reg]
        elif m == 'jalr' and len(o) == 1 and o[0].reg in gpr:
            t = gpr[o[0].reg]
            note = f'  ; call 0x{t:x}' + (f' {name_of(t)}' if name_of(t) else '')
        elif m == 'jal':
            t = int(op, 0)
            note = f'  ; -> {name_of(t)}' if name_of(t) else ''
        print(f'{ins.address:06x}: {int.from_bytes(ins.bytes, "big"):08x}  {m:<9} {op:<36}{note}')


if __name__ == '__main__':
    main()
