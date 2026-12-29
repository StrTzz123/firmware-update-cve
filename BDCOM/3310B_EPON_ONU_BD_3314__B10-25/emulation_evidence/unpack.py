"""Unpack this BDCO v3 image with its own block decoder. All offsets are sample specific."""
import hashlib, struct, zlib
from pathlib import Path
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_BIG_ENDIAN
from unicorn.mips_const import (UC_MIPS_REG_SP, UC_MIPS_REG_RA, UC_MIPS_REG_A0,
                                UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_PC, UC_MIPS_REG_V0)
F = Path('sample.fw').read_bytes()
assert hashlib.sha256(F).hexdigest() == 'ee38ce80ad30e1c5e995982c5464d4d36d557ea75938b6843fcaf95b960e4ef8'
dest = Path('_work/unpacked')
dest.mkdir(exist_ok=True)
magic, ver, entry, addr, clen, start = struct.unpack_from('>4s5I', F)
end = start + clen
assert (magic, ver, entry, addr, start, end)==(b'BDCO',3,0x80008000,0x80008000,0x2040,0x50c9c3)
expected = int.from_bytes(F[0x24:0x28], 'big')
crc = zlib.crc32(F[:0x24]+bytes(4)+F[0x28:end]) ^ 0xffffffff
print(f'{magic!r} v{ver} entry={entry:#x} load={addr:#x}, compressed SYS [{start:#x},{end:#x}) {clen} B')
print(f'Header (CRC field zeroed) + compressed data CRC32, no final complement: got={crc:#010x} expected={expected:#010x}')
assert crc==expected
romoff = end+8
rom = F[romoff:]
assert len(rom)==0x80000
z = zlib.decompressobj()
boot = z.decompress(F[0x510dfc:],2<<20)
assert z.eof and len(boot)==1019264
print(f'ROM [{romoff:#x},{len(F):#x}), zlib [0x510dfc,{len(F)-len(z.unused_data):#x}) -> {len(boot)} B')
for name, data in [('header.bin',F[:start]),('SYS.blocks',F[start:end]),('rom-prefix.bin',F[end:romoff]),
                   ('rom.bin',rom),('bootstrap.bin',boot)]:
    (dest/name).write_bytes(data)
# Run only the offline block decoder in a private MIPS address space.
# Model its single scratch malloc(0x80014) / free in RAM. Disk images remain unchanged.
u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
u.mem_map(0x4000000,0x200000)
u.mem_write(0x4000000,boot)
u.mem_map(0x100000,0x100000)
u.mem_write(0x40a20f4, bytes.fromhex('03e00008 3c028014'))  # jr ra; lui v0,0x8014
u.mem_write(0x40a2104, bytes.fromhex('03e00008 00000000'))  # jr ra; nop

def decode(block):
    u.mem_write(0x100000,block)
    for r,v in ((UC_MIPS_REG_SP,0x801fe000),(UC_MIPS_REG_RA,0x801ff000),
                (UC_MIPS_REG_A0,0x80100000),(UC_MIPS_REG_A1,len(block)),(UC_MIPS_REG_A2,0x80120000)):
        u.reg_write(r,v)
    u.emu_start(0x8400d0d4,0x801ff000,timeout=3000000)
    n = u.reg_read(UC_MIPS_REG_V0)
    assert u.reg_read(UC_MIPS_REG_PC)==0x801ff000 and n==(int.from_bytes(block[:2],'big') or 32768)
    return u.mem_read(0x120000,n)

p=start
with (dest/'system.bin').open('wb') as out, Path('out/blocks.tsv').open('w') as log:
    print('index','offset','compressed','crc_low16','out_offset','decoded',sep='\t',file=log)
    for ix,n in enumerate(struct.unpack_from('>2048H',F,0x30)):
        if not n: break
        block=F[p:p+n]
        check=(zlib.crc32(block)^0xffffffff)&0xffff
        assert check==struct.unpack_from('>H',F,0x1030+ix*2)[0]
        payload=decode(block)
        print(ix,hex(p),n,hex(check),out.tell(),len(payload),sep='\t',file=log)
        out.write(payload)
        p+=n
    assert ix==510 and p==end
    print(f'All {ix} block checks and lengths OK. Output SYS {out.tell()} bytes.')
