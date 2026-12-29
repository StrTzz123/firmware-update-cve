#!/usr/bin/env python3
"""Function-level emulation of vendor ColdFire code contained in a B05-10 .hwg image.

Unicorn Engine (m68k, CPU model M5208 = ColdFire V2 core, big endian) executes the
UNMODIFIED vendor routines of the flash/QSPI driver block (file index 74, decoded
image offset 0xE5BCB).  The image produced by the public XOR transform is mapped at
its decoded offsets; SRAM, the RAM area at 0x80000000 used by the driver and the
MCF5282 peripheral block (IPSBAR 0x40000000, flash controller 0x40100000) are plain
memory.  Every write the vendor code performs to a peripheral is logged.

Only one callee is stubbed, outside the vendor code under test:
  * 0x4E1BC (delay) -> returns immediately (it lives in another code block).
Peripheral model (plain memory + one read hook): the QSPI "transfer finished" flag (QAR bit 0,
SPIF) is preset to 1 and every read of the receive register QWR hands out the next word of a
modelled transfer (A0 A1 A2 A3 ...).  Nothing else is intercepted.

Routines exercised (decoded-image offsets):
  0xE617C  clear bit 3 of the flash-controller customer register (CFMCUST byte @0x4010000C)
  0xE6192  set    bit 3 of the same register
  0xE6046  QSPI transfer: args d0 = queue depth, fp+12 = rx buffer, fp+16 = word count;
           (d0 >= count) takes the immediate path 0xE60D6..0xE617A: programs QAR/QIR/QMR,
           pushes a word into QDR (0x40000350) and collects `count` words from QWR (0x40000354)

usage: emu_cf_coldfire.py <decoded_image.bin> [more images...]
"""
import sys

from unicorn import *
from unicorn.m68k_const import *
import unicorn.m68k_const as C

FLASH = (0x00000000, 0x00100000)
SRAM = (0x20000000, 0x00010000)
PERIPH = (0x40000000, 0x00200000)      # IPSBAR space incl. flash module @0x40100000
RAM2 = (0x80000000, 0x00010000)        # driver globals 0x8000CA58..
STACK = 0x2000FFF0
STOP = 0x000FF000                      # "return address" used as emulation stop point

CFMCUST = 0x4010000C
QIR, QMR, QAR, QDR, QWR = 0x40000348, 0x40000344, 0x4000034C, 0x40000350, 0x40000354
DELAY = 0x4E1BC
REGS_D = [C.UC_M68K_REG_D0 + i for i in range(8)]
REGS_A = [C.UC_M68K_REG_A0 + i for i in range(8)]


class Machine:
    def __init__(self, image: bytes):
        uc = Uc(UC_ARCH_M68K, UC_MODE_BIG_ENDIAN)
        uc.ctl_set_cpu_model(UC_CPU_M68K_M5208)
        for base, size in (FLASH, SRAM, PERIPH, RAM2):
            uc.mem_map(base, size)
        uc.mem_write(0, image[:FLASH[1]])
        self.uc = uc
        self.writes = []
        self.insn = 0
        uc.hook_add(UC_HOOK_MEM_WRITE, self._on_write, begin=PERIPH[0], end=PERIPH[0] + PERIPH[1] - 1)
        uc.hook_add(UC_HOOK_CODE, self._stub_delay, begin=DELAY, end=DELAY)
        uc.hook_add(UC_HOOK_CODE, self._count)
        uc.hook_add(UC_HOOK_MEM_READ, self._qwr_feed, begin=QWR, end=QWR + 1)
        self.rx_seq = iter(())

    def _count(self, uc, address, size, user_data):
        self.insn += 1

    def _on_write(self, uc, access, address, size, value, user_data):
        self.writes.append((address, value & ((1 << (8 * size)) - 1)))

    def _qwr_feed(self, uc, access, address, size, value, user_data):
        # QSPI receive register: every read hands out the next word of the modelled transfer
        uc.mem_write(QWR + 1, bytes((next(self.rx_seq, 0),)))

    def _stub_delay(self, uc, address, size, user_data):
        sp = uc.reg_read(C.UC_M68K_REG_A7)
        ret = int.from_bytes(uc.mem_read(sp, 4), 'big')
        uc.reg_write(C.UC_M68K_REG_A7, sp + 4)
        uc.reg_write(C.UC_M68K_REG_D0, 0)
        uc.reg_write(C.UC_M68K_REG_PC, ret)

    def call(self, func: int, d=None, a=None, stack=()):
        self.writes = []
        self.insn = 0
        uc = self.uc
        for i, r in enumerate(REGS_D):
            uc.reg_write(r, (d or {}).get(i, 0))
        for i, r in enumerate(REGS_A):
            uc.reg_write(r, (a or {}).get(i, 0) if i < 7 else STACK)
        uc.reg_write(C.UC_M68K_REG_A7, STACK)
        # m68k: [A7] = return address, stack arguments follow at [A7+4], [A7+8], ...
        frame = STOP.to_bytes(4, 'big') + b''.join(x.to_bytes(4, 'big') for x in stack)
        uc.mem_write(STACK, frame)
        uc.emu_start(func, STOP, count=500000)
        return uc.reg_read(C.UC_M68K_REG_D0)

    def wfmt(self, names=(CFMCUST,)):
        out = []
        for address, value in self.writes:
            what = {CFMCUST: 'CFMCUST', QDR: 'QDR', QAR: 'QAR', QIR: 'QIR', QMR: 'QMR'}.get(address, '0x%06x' % address)
            out.append('%s<-0x%02x' % (what, value))
        return ', '.join(out)


def run(image: bytes, label: str) -> None:
    m = Machine(image)
    print('== %s' % label)
    m.uc.mem_write(CFMCUST, b'\xff')
    m.call(0xE617C)
    print('0xE617C CFMCUST clear bit3   code %s : CFMCUST 0xFF -> 0x%02X   [%d insns, %s]' % (
        image[0xE617C:0xE617E].hex(' '), m.uc.mem_read(CFMCUST, 1)[0], m.insn, m.wfmt()))
    m.uc.mem_write(CFMCUST, b'\x00')
    m.call(0xE6192)
    print('0xE6192 CFMCUST set bit3     code %s : CFMCUST 0x00 -> 0x%02X   [%d insns, %s]' % (
        image[0xE6192:0xE6194].hex(' '), m.uc.mem_read(CFMCUST, 1)[0], m.insn, m.wfmt()))
    m.uc.mem_write(QAR, b'\x00\x01')                 # SPIF (transfer finished) = 1
    m.rx_seq = iter((0xA0, 0xA1, 0xA2, 0xA3, 0xA4, 0xA5, 0xA6, 0xA7))
    buf = SRAM[0] + 0x100
    # args: d0 = 4 (queue depth), fp+12 = rx buffer, fp+16 = word count (4)
    # -> "immediate transfer" path 0xE60D6..0xE617A: 4 received words land in the buffer
    m.call(0xE6046, d={0: 4}, stack=(0, buf, 4))
    print('0xE6046 QSPI transfer x4      code %s : rx buffer <- %s   [%d insns, %s]' % (
        image[0xE613E:0xE6140].hex(' '), bytes(m.uc.mem_read(buf, 4)).hex(' '), m.insn, m.wfmt((QDR, QAR, QIR, QMR))))


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    for path in sys.argv[1:]:
        run(open(path, 'rb').read(), path)
    return 0


if __name__ == '__main__':
    sys.exit(main())
