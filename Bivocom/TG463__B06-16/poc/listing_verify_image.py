#!/usr/bin/env python3
"""Annotated capstone listing of main() in usr/sbin/verify_image (B06-16).
Instruction text is taken from the real binary; the right-hand comments are the analyst's.
usage: listing_verify_image.py <rootfs/usr/sbin/verify_image> <out.txt>
"""
import struct, sys
import capstone

path, dest = sys.argv[1], sys.argv[2]
d = open(path, 'rb').read()
BASE = 0x400000


def u32(o):
    return struct.unpack_from('<I', d, o)[0]


dyn = {}
o = 0x160
while True:
    tag, val = u32(o), u32(o + 4)
    o += 8
    if tag == 0:
        break
    dyn[tag] = val
st, sym = dyn[5] - BASE, dyn[6] - BASE


def nm(i):
    no = u32(sym + i * 16)
    return d[st + no: d.index(b'\0', st + no)].decode()


jmprel, pltrelsz = dyn[23] - BASE, dyn[2]
imports = [nm(u32(jmprel + i * 8 + 4) >> 8) for i in range(pltrelsz // 8)]
got2name = {u32(jmprel + i * 8): nm(u32(jmprel + i * 8 + 4) >> 8) for i in range(pltrelsz // 8)}
plt = {0x400ae0: 0x410b88, 0x400b00: 0x410b90, 0x400b30: 0x410b9c, 0x400b40: 0x410ba0,
       0x400b50: 0x410ba4, 0x400b60: 0x410ba8}
strs = {0x400a08: 'usage text', 0x400a5c: '"Specify an Image file"', 0x400a74: '"Fails to open %s"',
        0x400a88: '"Fails to read %s"', 0x400a9c: '"Image name is %s"'}
note = {
    0x400670: 'main(argc, argv)',
    0x4006a4: 'argv[1] = image path',
    0x4006ac: 'PLT open   -> fd = open(argv[1], O_RDONLY)',
    0x4006c4: 'PLT printf -> "Fails to open %s", then return 1',
    0x4006d8: 'stack buffer for the file head',
    0x4006dc: 'PLT read   -> read(fd, buf, 0x40): only the first 64 bytes are looked at',
    0x4006e0: '(delay slot) a2 = 0x40',
    0x4006f4: 'PLT printf -> "Fails to read %s", then return 1',
    0x400710: 'PLT memcpy -> copy of the 64-byte head (0x18..0x58)',
    0x40071c: 'a0 = "Image name is %s"',
    0x400720: 'PLT printf -> prints the name found at head+0x20',
    0x400724: '(delay slot) a1 = 0x18 + 0x20 -> ih_name, offset 32 of the uImage header',
    0x400728: 'argv[2] = platform string ("MT7621"/"MT7628")',
    0x40072c: 'PLT strstr -> strstr(ih_name, argv[2])   <-- the whole "verification"',
    0x400738: 'PLT close',
    0x40073c: '(delay slot) s0 = (strstr() == NULL) ? 1 : 0',
    0x400744: 'return s0: 0 = image accepted',
}
md = capstone.Cs(capstone.CS_ARCH_MIPS, capstone.CS_MODE_MIPS32 + capstone.CS_MODE_LITTLE_ENDIAN)
lines = ['; usr/sbin/verify_image  (MIPS32 LE, uClibc)  main() at 0x400670, capstone listing',
         '; PLT imports (DT_JMPREL, %d entries): %s' % (len(imports), ' '.join(imports)),
         '; -> no digest, CRC or signature function is imported']
for ins in md.disasm(d[0x400670 - BASE:0x400758 - BASE], 0x400670):
    c = ''
    if ins.address in note:
        c = note[ins.address]
    m = ins.op_str
    if ins.mnemonic == 'jal':
        tgt = int(m, 16)
        if tgt in plt:
            c = ('[%s]' % got2name[plt[tgt]]) + (' ' + c if c else '')
    if ins.mnemonic == 'addiu' and m.startswith('$a0, $a0,') and ins.address == 0x40071c:
        c = 'a0 = 0x400a9c = "Image name is %s"'
    lines.append('%08x:  %-6s %-28s%s%s' % (ins.address, ins.mnemonic, m, '; ' if c else '', c))
open(dest, 'w').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
