#!/usr/bin/env python3
"""Linear-sweep ARM disassembler for the (XIP) U-Boot image in the Supermicro flash image.
usage: armdis.py <flash.bin> <start> <end>   (offsets == execution addresses, U-Boot runs XIP at 0x0)
Resyncs after invalid words (literal pools / data)."""
import sys, capstone
path, start, end = sys.argv[1], int(sys.argv[2], 0), int(sys.argv[3], 0)
data = open(path, 'rb').read()
md = capstone.Cs(capstone.CS_ARCH_ARM, capstone.CS_MODE_ARM)
pc = start
while pc < end:
    got = False
    for ins in md.disasm(data[pc:end], pc):
        raw = data[ins.address:ins.address + 4].hex()
        lit = ''
        # annotate PC-relative loads that read the literal pool (address == file offset for XIP)
        if ins.mnemonic.startswith('ldr') and '[pc, #' in ins.op_str:
            try:
                imm = int(ins.op_str.split('[pc, #')[1].rstrip(']'), 0)
                a = ((ins.address + 8) & ~3) + imm
                lit = '   ; [%08x] = %08x' % (a, int.from_bytes(data[a:a + 4], 'little'))
            except Exception:
                pass
        print("%08x: %-8x: %-8s %-44s%s" % (ins.address, int.from_bytes(data[ins.address:ins.address+4],'little'), ins.mnemonic, ins.op_str, lit))
        got = True
        pc = ins.address + 4
    if not got:
        print("%08x: %08x: <data/invalid>" % (pc, int.from_bytes(data[pc:pc + 4], 'little')))
        pc += 4
