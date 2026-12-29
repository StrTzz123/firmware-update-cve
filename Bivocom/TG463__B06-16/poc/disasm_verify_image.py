#!/usr/bin/env python3
"""Static re-verification of usr/sbin/verify_image (B06-16): list PLT imports and disassemble main()."""
import struct, sys
import capstone

path, start, end = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
data = open(path, 'rb').read()
BASE = 0x400000


def u16(off): return struct.unpack_from('<H', data, off)[0]
def u32(off): return struct.unpack_from('<I', data, off)[0]


# dynamic table at 0x400160
dyn = {}
off = 0x160
while True:
    tag, val = u32(off), u32(off + 4)
    off += 8
    if tag == 0:
        break
    dyn[tag] = val
strtab, symtab, symtabno = dyn[5] - BASE, dyn[6] - BASE, dyn[0x70000011]
jmprel, pltrelsz = dyn[23] - BASE, dyn[2]


def symname(idx):
    nameoff = u32(symtab + idx * 16)
    return data[strtab + nameoff: data.index(b'\0', strtab + nameoff)].decode()


got2name = {}
print('DT_JMPREL entries:', pltrelsz // 8, '(Elf32_Rel, 8 bytes each)')
for i in range(pltrelsz // 8):
    r_off, r_info = u32(jmprel + i * 8), u32(jmprel + i * 8 + 4)
    name = symname(r_info >> 8)
    got2name[r_off] = name
    print('  GOT 0x%08x <- %s' % (r_off, name))

md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_LITTLE_ENDIAN)
md.skipdata = True
gp = None
regs = {}
print('\n--- disassembly 0x%x..0x%x ---' % (start, end))
for ins in md.disasm(data[start - BASE:end - BASE], start):
    note = ''
    op = ins.op_str
    if ins.mnemonic == 'lui' and op.startswith('gp,'):
        gp = int(op.split(',')[1], 16) << 16
    if 'gp,' in op and gp is not None and ins.mnemonic in ('lw', 'addiu'):
        # lw v0, -31744(gp)  => absolute GOT address
        try:
            imm = int(op.split(',')[1].split('(')[0], 0)
            addr = (gp + imm) & 0xffffffff
            if addr in got2name:
                note = '   ; GOT -> %s' % got2name[addr]
            else:
                note = '   ; =0x%x' % addr
        except Exception:
            pass
    print('%08x:  %-8s %-34s%s' % (ins.address, ins.mnemonic, op, note))
