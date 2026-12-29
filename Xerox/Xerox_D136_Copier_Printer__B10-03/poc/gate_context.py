#!/usr/bin/env python3
"""B10-03 static evidence for the MiniOS boot gate (needs capstone: run with the iotverify python).

usage: python -I gate_context.py <rom-fff00000.bin> [start end ...]
 1) every `bl`/`b` in the MiniOS boot ROM that targets the checksum routine 0xFFF1A794
 2) disassembly of the code that leads into the dlID gate and of the checksum routine
    (image offsets are given as hex; runtime address = 0xFFF00000 + offset)
"""
import struct
import sys

import capstone as cs

rom = open(sys.argv[1], 'rb').read()
BASE = 0xFFF00000
CSUM = 0xFFF1A794
md = cs.Cs(cs.CS_ARCH_PPC, cs.CS_MODE_32 | cs.CS_MODE_BIG_ENDIAN)
w = struct.unpack('>%dI' % (len(rom) // 4), rom)
ranges = [(int(a, 16), int(b, 16)) for a, b in zip(sys.argv[2::2], sys.argv[3::2])] or [
    (0x5480, 0x558C),    # ... "download mode normal set", osGetNvramInfo(0x100) -> r29
    (0x558C, 0x55CC),    # the gate: tag compare
    (0x5684, 0x56A4),    # mtlr r31 ; blrl
    (0x58B0, 0x58CC),    # inflate call and its result test
    (0x58CC, 0x5944),    # inflate-failure branch: prints, checksum routine called at 0xFFF058FC
    (0x55C8, 0x55FC),    # no image to start: "[OS] downLoad.bin ERROR (116, 317)", fatal handler 0xFFF283A0
    (0x28850, 0x289A0),  # boot-time Program ROM CheckSum (the other four call sites)
    (0x19CE8, 0x19D54),  # osGetNvramInfo(kind): jump table
    (0x19E68, 0x19E88),  # kind 0x100 handler tail: read 4 bytes at r4
    (0x19F54, 0x19F60),  # kind 0x100 handler: r4 = 0xF8000008
    (0x1A794, 0x1A7E4),  # checksum routine (base, size, unit)
]


def st(a):
    o = a - BASE
    if 0 <= o < len(rom) - 8:
        t = rom[o:o + 100].split(b'\0')[0]
        if len(t) >= 6 and all(32 <= c < 127 or c in (10, 9) for c in t):
            return '   ; "%s"' % t.decode().replace('\n', '\\n')
    return ''


print('MiniOS ROM image: %d bytes, executed at 0x%08X' % (len(rom), BASE))
print('== call sites of the checksum routine 0x%08X in the MiniOS ROM ==' % CSUM)
for i, ins in enumerate(w):
    if (ins >> 26) == 18:                                   # b / bl
        li = ins & 0x03FFFFFC
        if li & 0x02000000:
            li -= 0x04000000
        tgt = (BASE + i * 4 + li) & 0xffffffff
        if tgt == CSUM:
            print('  0x%08X  %s 0x%08x' % (BASE + i * 4, 'bl' if ins & 3 else 'b', tgt))

for s, e in ranges:
    print('\n== code 0x%08X..0x%08X (image offset 0x%X) ==' % (BASE + s, BASE + e - 4, s))
    regs = {}
    for ins in md.disasm(rom[s:e], BASE + s):
        op = [x.strip() for x in ins.op_str.split(',')]
        extra = ''
        if ins.mnemonic == 'lis' and op[0] != 'r0':
            regs[op[0]] = (int(op[1], 0) << 16) & 0xffffffff
        elif ins.mnemonic == 'addi' and len(op) == 3 and op[1] == op[0] and op[0] in regs:
            a = (regs.pop(op[0]) + int(op[2], 0)) & 0xffffffff
            extra = '   ; = 0x%08x%s' % (a, st(a))
        elif ins.mnemonic == 'ori' and len(op) == 3 and op[1] == op[0] and op[0] in regs:
            a = regs.pop(op[0]) | int(op[2], 0)
            extra = '   ; = 0x%08x%s' % (a, st(a))
        elif ins.mnemonic in ('bl', 'b', 'bne', 'beq', 'bge', 'ble', 'bgt', 'blt', 'bdz', 'bdnz') and op[-1].startswith('0x'):
            extra = '   ; -> 0x%08x%s' % (int(op[-1], 16), st(int(op[-1], 16)))
        print('%08x  %-8s %s%s' % (ins.address, ins.mnemonic, ins.op_str, extra))
