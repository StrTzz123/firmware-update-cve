#!/usr/bin/env python3
"""B09-24: build the entry-patch harness = SCRATCH COPY of the vendor `nos` + driver.

usage: make_drv.py <original_nos> <drv.o> <output_nos_drv>

The driver object (MIPS32 BE, -mno-abicalls -fno-pic -G0) is "linked" by hand at the address of
OpenSSL hardware-engine functions (aep_close_connection .. before OCSP_SERVICELOC_free) and
e_entry is pointed at its _start.  The input binary is only read; nothing else is patched.
"""
import sys, struct
from elftools.elf.elffile import ELFFile

R_NONE, R_32, R_26, R_HI16, R_LO16, R_PC16 = 0, 2, 4, 5, 6, 10
ALIGIN = 16

def load(path):
    f = open(path, 'rb'); return f.read(), ELFFile(f)

def main():
    nos, ne = load(sys.argv[1])
    obj, oe = load(sys.argv[2])
    out_path = sys.argv[3]

    # ---- where the driver goes, taken from the vendor symbol table
    nsyms = {s.name: s['st_value'] for s in ne.get_section_by_name('.symtab').iter_symbols() if s.name}
    START = nsyms['aep_close_connection']
    END = nsyms['OCSP_SERVICELOC_free']
    segs = [(p['p_vaddr'], p['p_filesz'], p['p_offset']) for p in ne.iter_segments() if p['p_type'] == 'PT_LOAD']

    def v2o(v):
        for va, sz, off in segs:
            if va <= v < va + sz:
                return v - va + off
        raise SystemExit('vaddr %#x not in a PT_LOAD segment' % v)

    # ---- layout of the driver's allocatable sections
    order = ['.text', '.rodata', '.rodata.str1.1', '.data', '.bss']
    secs = []
    off = 0
    for name in order:
        sec = oe.get_section_by_name(name)
        if sec is None or sec['sh_size'] == 0:
            continue
        off = (off + ALIGIN - 1) & ~(ALIGIN - 1)
        secs.append((sec, off))
        off += sec['sh_size']
    if START + off > END:
        raise SystemExit('driver (%d bytes) does not fit in %#x..%#x' % (off, START, END))
    image = bytearray(bytes(off))               # .bss stays zero
    for sec, o in secs:                         # copy section contents (.bss is NOBITS -> left zero)
        if sec.header['sh_type'] != 'SHT_NOBITS':
            image[o:o + sec['sh_size']] = sec.data()

    symtab = oe.get_section_by_name('.symtab')
    syms = list(symtab.iter_symbols())
    secnames = [oe.get_section(i).name for i in range(oe.num_sections())]
    def S(symidx):
        s = syms[symidx]
        if s['st_shndx'] == 'SHN_UNDEF' or s['st_shndx'] == 'SHN_ABS':
            raise SystemExit('unsupported relocation against %s' % s.name)
        name = secnames[s['st_shndx']]
        for sec, o in secs:
            if sec.name == name:
                return START + o + s['st_value']
        raise SystemExit('symbol section not laid out: %s' % name)

    def sect_off(secidx):
        sec = oe.get_section(secidx)
        for s2, o in secs:
            if s2.name == sec.name:
                return o
        raise SystemExit('relocated section not laid out: %s' % sec.name)

    # ---- relocations (MIPS REL: addend lives in the instruction word)
    stats = {}
    for rsec in oe.iter_sections():
        if rsec.header['sh_type'] != 'SHT_REL':
            continue
        tgt = rsec['sh_info']
        if oe.get_section(tgt).header['sh_type'] == 'SHT_NOBITS' \
                or oe.get_section(tgt).name not in [s.name for s, _ in secs]:
            continue
        base = sect_off(tgt)
        pending_hi = []                            # (pos, symidx) waiting for their LO16 pair
        for r in rsec.iter_relocations():
            typ, si, ro = r['r_info_type'], r['r_info_sym'], r['r_offset']
            pos = base + ro
            insn = struct.unpack('>I', image[pos:pos + 4])[0]
            if typ == R_NONE:
                continue
            elif typ == R_32:
                val = (insn + S(si)) & 0xffffffff
                image[pos:pos + 4] = struct.pack('>I', val)
            elif typ == R_26:
                tgt_addr = S(si) + ((insn & 0x03ffffff) << 2)
                if (tgt_addr & 0xf0000000) != ((START + pos + 4) & 0xf0000000):
                    raise SystemExit('jal target out of segment')
                image[pos:pos + 4] = struct.pack('>I', (insn & ~0x03ffffff) | ((tgt_addr >> 2) & 0x03ffffff))
            elif typ == R_HI16:
                pending_hi.append((pos, si, insn))
            elif typ == R_LO16:
                a_lo = insn & 0xffff
                if a_lo >= 0x8000:
                    a_lo -= 0x10000
                val = S(si) + a_lo
                image[pos:pos + 4] = struct.pack('>I', (insn & 0xffff0000) | (val & 0xffff))
                for hp, hs, hi_insn in [h for h in pending_hi if h[1] == si]:
                    a_hi = (hi_insn & 0xffff) << 16
                    v = S(hs) + a_hi + a_lo       # AHL = (AHI << 16) + sign-extended ALO
                    hi = ((v + 0x8000) >> 16) & 0xffff
                    image[hp:hp + 4] = struct.pack('>I', (hi_insn & 0xffff0000) | hi)
                pending_hi = [h for h in pending_hi if h[1] != si]
            elif typ == R_PC16:
                a = insn & 0xffff
                if a >= 0x8000:
                    a -= 0x10000
                tgt_addr = ((START + pos + 4) + (a << 2)) & 0xffffffff
                rel = (S(si) - (START + pos + 4)) >> 2
                image[pos:pos + 4] = struct.pack('>I', (insn & 0xffff0000) | (rel & 0xffff))
            else:
                raise SystemExit('unhandled relocation type %d at %s+0x%x' % (typ, rsec.name, ro))
            stats[typ] = stats.get(typ, 0) + 1
        if pending_hi:
            raise SystemExit('unpaired HI16 in %s' % rsec.name)

    # ---- write the driver into the scratch copy and repoint e_entry
    patch = bytearray(nos)
    o0 = v2o(START)
    patch[o0:o0 + len(image)] = image
    entry = None
    for s in syms:
        if s.name == '_start':
            entry = S(syms.index(s))
    if entry is None:
        raise SystemExit('_start not found')
    patch[0x18:0x1c] = struct.pack('>I', entry)
    assert patch[:0x18] == nos[:0x18] and len(patch) == len(nos)
    with open(out_path, 'wb') as f:
        f.write(patch)

    changed = sum(1 for i in range(0, len(nos), 4096) if patch[i:i + 4096] != nos[i:i + 4096])
    print('driver sections : ' + ', '.join('%s@0x%08x(%d)' % (s.name, START + o, s['sh_size']) for s, o in secs))
    print('driver size     : %d bytes placed at 0x%08x..0x%08x (OpenSSL hw-engine code, %d 4K pages differ)' % (
        off, START, START + off, changed))
    print('relocations     : ' + ', '.join({0: 'NONE', 2: 'R_MIPS_32', 4: 'R_MIPS_26', 5: 'R_MIPS_HI16', 6: 'R_MIPS_LO16', 10: 'R_MIPS_PC16'}[t] + ' x%d' % c for t, c in sorted(stats.items())))
    print('e_entry         : 0x%08x -> 0x%08x (_start)' % (struct.unpack('>I', nos[0x18:0x1c])[0], entry))
    print('wrote %s' % out_path)

if __name__ == '__main__':
    main()
