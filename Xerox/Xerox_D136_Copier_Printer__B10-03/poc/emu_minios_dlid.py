#!/usr/bin/env python3
"""B10-03 - Xerox D136 Copier/Printer, software 35.02.21 (WengeXC, VxWorks 6.3 / PowerPC).

Function-level emulation (Unicorn, PPC32 big-endian) of the boot-ROM "MiniOS" gate that
decides whether the `dlID` record (the "downLoad.bin" stage of the firmware package) is
loaded and started.

Vendor code used (unmodified bytes of the MiniOS ROM image that the package writes to
flash 0xFFF00000, executed at its real address 0xFFF00000):

  0xFFF0558C  record pointer in r29 -> tag/size/checksum/offset are read
  0xFFF055B0  tag == 'dlID' ?  -> 0xFFF058B0
  0xFFF058B0  bl 0xFFF4D488 (inflate src -> 0x00010000)
  0xFFF058C4  result != -1    ->  0xFFF055BC
  0xFFF055BC  r30 == 0 && r31 != 0  -> 0xFFF05684 -> 0xFFF056A0 `blrl` (jump to r31 = 0x10000)
  0xFFF1A794  additive checksum routine (sum of 32-bit words); on the download path it is called only
              after a failed inflate (0xFFF058FC) for the "[OS] CheckSum" print - the stored field is
              never compared with it

r29 holds the record address that the ROM fetched with osGetNvramInfo(0x100) (4 bytes at 0xE0000008);
r31 is 0xFFF80000 (normal boot image) unless the tag is `dlID`, in which case it becomes 0x10000.

Only I/O is stubbed: the print routine 0xFFF0B87C, three cache/init helpers called just
before the jump, the inflate wrapper 0xFFF4D488 (host zlib, same format the ROM's
"inflate 1.2.3" expects) and the fatal handler 0xFFF283A0.  The tag compare, the field
parsing, the branch decisions and the checksum loop are the vendor's own instructions.

Usage (iotverify env: unicorn + capstone):
  ~/.conda/envs/iotverify/bin/python -I emu_minios_dlid.py <D136CP_XC_350221_171006.bin>
"""
import hashlib
import re
import struct
import sys
import zlib

from unicorn import Uc, UcError, UC_ARCH_PPC, UC_MODE_PPC32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn import ppc_const as R

ROM_BASE = 0xFFF00000
ROM_SIZE = 0x80000
FLASH_DL = 0xF8000000          # destination of the dlID block (DOWNLOAD DATA table entry @0x380)
FLASH_ROM = 0xFFF00000         # destination of the MiniOS ROM  (table entry @0x3F0)
LOAD_ADDR = 0x00010000

E_CHECK = 0xFFF0558C           # entry of this fragment
A_PRINT = 0xFFF0B87C
A_INFLATE = 0xFFF4D488
A_NOP = (0xFFF024F8, 0xFFF2FAEC, 0xFFF0B164)
A_FATAL = 0xFFF283A0
A_JUMP = (0xFFF056A0, 0xFFF054E4)   # both `mtlr r31 ; crclr cr1eq ; blrl` sequences
A_CSUM = 0xFFF1A794            # additive checksum (base, size, unit)
# second stage, inside the started downLoad.bin (downLoad.bin base = 0x00010000)
A_OUTER = 0x000DC7E0            # downLdrSumCheckForOuter(hdr, dataOffset, dataLen)
A_PRINT2 = 0x00196698           # print(fmt, ...) used by downLdr
A_ERRLOG = 0x000DBC88           # downLdr error-state routine called on the failure path
HDR_BUF = 0x00400000
DATA_BUF = 0x00400100
SENTINEL = 0x0007F000
STACK = 0x0007E000

TRACE = bool(int(__import__('os').environ.get('EMU_TRACE', '0')))

reg = lambda n: getattr(R, 'UC_PPC_REG_%d' % n)
UC_R = [reg(i) for i in range(32)]


def log(line):
    assert len(line) <= 110, line
    print(line)


def cstr(uc, addr, limit=256):
    out = b''
    while len(out) < limit:
        c = uc.mem_read(addr + len(out), 1)
        if c == b'\0':
            break
        out += c
    return out


def fmt(uc, faddr, args):
    fmtstr = cstr(uc, faddr).decode('latin1')
    it = iter(list(args))

    def sub(m):
        k = m.group(1)
        if k == '%':
            return '%'
        v = next(it)
        if k == 's':
            return cstr(uc, v).decode('latin1')
        if k == 'd':
            return str(struct.unpack('>i', struct.pack('>I', v & 0xffffffff))[0])
        return '%x' % v
    return re.sub(r'%[-0-9]*([xds%])', sub, fmtstr)


class MiniOS:
    def __init__(self, rom, block, host_inflate=True):
        uc = self.uc = Uc(UC_ARCH_PPC, UC_MODE_PPC32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(0x00000000, 0x00800000)             # RAM: image @0x10000, stack, sentinel
        uc.mem_map(0x07800000, 0x00010000)             # scratch page used by the ROM inflate wrapper
        uc.mem_map(FLASH_DL, 0x00200000)               # flash window holding the dlID block
        uc.mem_map(ROM_BASE, ROM_SIZE)
        uc.mem_write(ROM_BASE, rom)
        uc.mem_write(FLASH_DL, block)
        self.stop = None
        self.host_inflate = host_inflate
        self.img = b''
        uc.hook_add(UC_HOOK_CODE, self.h_print, begin=A_PRINT, end=A_PRINT)
        uc.hook_add(UC_HOOK_CODE, self.h_inflate, begin=A_INFLATE, end=A_INFLATE)
        for a in A_NOP:
            uc.hook_add(UC_HOOK_CODE, self.h_nop, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self.h_stop('fatal error handler'), begin=A_FATAL, end=A_FATAL)
        for a in A_JUMP:
            uc.hook_add(UC_HOOK_CODE, self.h_jump, begin=a, end=a)
        uc.hook_add(UC_HOOK_CODE, self.h_stop('returned to caller'), begin=SENTINEL, end=SENTINEL)
        uc.hook_add(UC_HOOK_CODE, self.h_print, begin=A_PRINT2, end=A_PRINT2)
        uc.hook_add(UC_HOOK_CODE, self.h_errlog, begin=A_ERRLOG, end=A_ERRLOG)
        if TRACE:
            uc.hook_add(UC_HOOK_CODE, self.h_trace, begin=0xFFF05480, end=0xFFF05950)
            uc.hook_add(UC_HOOK_CODE, self.h_trace, begin=A_CSUM, end=A_CSUM + 0xE0)

    def h_trace(self, uc, address, size, ud):
        log('  trace | pc=0x%08x r3=%08x r30=%08x r31=%08x lr=%08x' % (address, self.reg(3), self.reg(30), self.reg(31), self.uc.reg_read(R.UC_PPC_REG_LR)))

    def reg(self, n):
        return self.uc.reg_read(UC_R[n]) if isinstance(n, int) else self.uc.reg_read(n)

    def ret(self, value=None):
        if value is not None:
            self.uc.reg_write(UC_R[3], value & 0xffffffff)
        self.uc.reg_write(R.UC_PPC_REG_LR, self.uc.reg_read(R.UC_PPC_REG_LR) or SENTINEL)
        self.uc.reg_write(R.UC_PPC_REG_PC, self.uc.reg_read(R.UC_PPC_REG_LR))

    def h_nop(self, uc, address, size, ud):
        uc.reg_write(UC_R[3], 0)
        self.ret()

    def h_print(self, uc, address, size, ud):
        args = [self.reg(i) for i in range(4, 10)]
        log('  serial| %s' % fmt(uc, self.reg(3), args).rstrip('\n'))
        self.ret(0)

    def h_inflate(self, uc, address, size, ud):
        src, dst, n = self.reg(3), self.reg(4), self.reg(5)
        raw = bytes(uc.mem_read(src, n))
        z = raw[1:n - 2]                          # as the ROM wrapper does: stream = src+1, length = size-3
        try:
            img = zlib.decompress(z)                   # strict: checks the Adler-32 trailer
            uc.mem_write(dst, img)
            self.img = img
            log('  stub  | inflate(src=0x%08x, dst=0x%08x, len=0x%x) -> OK, %d bytes written' % (src, dst, n, len(img)))
            self.ret(0)
        except zlib.error as e:
            log('  stub  | inflate(src=0x%08x, dst=0x%08x, len=0x%x) -> zlib error' % (src, dst, n))
            log('         | %s' % str(e))
            self.ret(0xffffffff)

    def h_errlog(self, uc, address, size, ud):
        log('  stub  | downLdr error-state routine 0x%08x called' % address)
        self.ret(0)

    def call(self, addr, args, limit=20_000_000):
        """Call one vendor function with r3.. arguments; returns (r3, stop reason)."""
        uc = self.uc
        uc.reg_write(UC_R[1], STACK)
        uc.reg_write(R.UC_PPC_REG_LR, SENTINEL)
        for i, v in enumerate(args):
            uc.reg_write(UC_R[3 + i], v)
        self.stop = None
        try:
            uc.emu_start(addr, SENTINEL, count=limit)
        except UcError as e:
            self.stop = 'unicorn fault: %s (pc=0x%08x)' % (e, self.reg(R.UC_PPC_REG_PC))
        return self.reg(3), self.stop or 'returned to caller'

    def h_stop(self, why):
        def hook(uc, address, size, ud):
            self.stop = '%s (pc=0x%08x, r3=0x%x, r4=0x%x)' % (why, address, self.reg(3), self.reg(4))
            uc.emu_stop()
        return hook

    def h_jump(self, uc, address, size, ud):
        self.stop = 'blrl @0x%08x: control transferred to r31 = 0x%08x' % (address, self.reg(31))
        uc.emu_stop()

    def run(self, start, limit=50_000_000):
        uc = self.uc
        uc.reg_write(UC_R[1], STACK)
        uc.reg_write(R.UC_PPC_REG_LR, SENTINEL)
        uc.reg_write(R.UC_PPC_REG_PC, start)
        self.stop = None
        try:
            uc.emu_start(start, 0, count=limit)
        except UcError as e:
            self.stop = 'unicorn fault: %s (pc=0x%08x)' % (e, self.reg(R.UC_PPC_REG_PC))
        return self.stop

    def vendor_checksum(self, base, size):
        """Run the ROM's own additive checksum routine 0xFFF1A794(base, size, unit=4)."""
        return self.call(A_CSUM, (base, size, 4))[0]


def parse_package(bin_):
    """Return (MiniOS ROM image bytes, dlID block bytes) using the package's own tables."""
    def u32(p):
        return struct.unpack_from('>I', bin_, p)[0]
    assert bin_[0x314:0x324] == b'DOWNLOAD DATA   ' and bin_[0x334:0x341] == b'CNT WEN XC ST'
    assert bin_[0x3FC:0x400] == b'dlID'
    rom_addr, rom_size, rom_rel = struct.unpack_from('>III', bin_, 0x3F0)
    dl_addr, dl_size, dl_rel = struct.unpack_from('>III', bin_, 0x380)
    assert (rom_addr, dl_addr) == (FLASH_ROM, FLASH_DL)
    rom = bin_[rom_rel + 0x314: rom_rel + 0x314 + rom_size]
    block = bin_[dl_rel + 0x314: dl_rel + 0x314 + dl_size]
    return rom, block


def describe(block):
    tag, ident, size, csum = struct.unpack_from('>4sIII', block, 0)
    return tag, ident, size, csum


def run_gate(label, rom, block, marker=None):
    tag, ident, size, csum = describe(block)
    log('')
    log('[%s] dlID record: tag=%r id=0x%x size=0x%x stored CheckSum=0x%08x' % (label, tag, ident, size, csum))
    m = MiniOS(rom, block)
    m.uc.reg_write(UC_R[29], FLASH_DL)      # record pointer (0xFFF19CE8(0x100) on the device)
    m.uc.reg_write(UC_R[30], 0)
    m.uc.reg_write(UC_R[31], FLASH_DL)      # overwritten inside the fragment: lis r31,-8 (0xFFF80000), then 0x10000
    stop = m.run(E_CHECK)
    log('  stop  | %s' % stop)
    if stop and 'control transferred' in stop and stop.endswith('0x%08x' % LOAD_ADDR):
        loaded = bytes(m.uc.mem_read(LOAD_ADDR, len(m.img)))
        log('  image | %d bytes loaded at 0x%08x: sha256=%s, marker %s' % (
            len(loaded), LOAD_ADDR, hashlib.sha256(loaded).hexdigest()[:16],
            ('found at 0x%08x' % (LOAD_ADDR + loaded.find(marker))) if marker and marker in loaded else 'n/a'))
    return stop


def main():
    bin_ = open(sys.argv[1], 'rb').read()
    log('firmware: %s size=%d sha256=%s' % (__import__('os').path.basename(sys.argv[1]), len(bin_), hashlib.sha256(bin_).hexdigest()[:16]))
    rom, block = parse_package(bin_)
    log('MiniOS ROM image: 0x%x bytes at flash 0x%08x, sha256=%s' % (len(rom), FLASH_ROM, hashlib.sha256(rom).hexdigest()[:16]))
    tag, ident, size, csum = describe(block)

    # ---- 1. the vendor checksum routine on the shipped payload -----------------------------
    m = MiniOS(rom, block)
    v = m.vendor_checksum(FLASH_DL + 0x20, size)
    log('')
    log('[checksum] vendor routine 0xFFF1A794(base=0x%08x, size=0x%x, unit=4) -> 0x%08X' % (FLASH_DL + 0x20, size, v))
    log('[checksum] stored in dlID record -> 0x%08X  (%s)' % (
        csum, 'EQUAL: field is this additive word sum' if v == csum else 'DIFFERENT: field is not reproduced'))

    # ---- 2. shipped package ----------------------------------------------------------------
    run_gate('shipped' if b'B10-03 FORGED' not in zlib.decompress(block[0x21:0x21 + size - 3]) else 'forged.bin',
            rom, block, marker=b'B10-03 FORGED downLoad.bin.')

    # ---- 3. forged package: payload modified, recompressed, CheckSum left stale --------------
    payload = zlib.decompress(block[0x20 + 1:0x20 + 1 + size - 3])
    marker = b'B10-03 FORGED downLoad.bin.'           # same replacement as poc/forge_package.py
    victim = b'downLdr:force download mode'
    if marker in payload:                         # input was produced by poc/forge_package.py
        log('')
        log('[forged] input already carries %r - steps 3/4 of the self-test are skipped' % marker)
        return
    assert len(marker) == len(victim) and payload.count(victim) == 1
    patched = payload.replace(victim, marker)
    z = zlib.compress(patched, 9)
    forged = (struct.pack('>4sIII', b'dlID', ident, len(z) + 3, csum) + b'\x00' * 0x10 + b'\x08' + z
              + b'\xff' * (len(block) - 0x21 - len(z)))
    run_gate('forged, stale CheckSum', rom, forged, marker)

    # ---- 4. same forged package with the additive CheckSum recomputed by the vendor routine ---
    m = MiniOS(rom, forged)
    t, i2, s2, _ = describe(forged)
    v2 = m.vendor_checksum(FLASH_DL + 0x20, s2)
    forged2 = struct.pack('>4sIII', b'dlID', i2, s2, v2) + forged[0x10:]
    log('')
    log('[checksum] vendor routine on forged payload -> 0x%08X, written into record' % v2)
    run_gate('forged, new CheckSum', rom, forged2, marker)

    # ---- 5. negative control: corrupted compressed data (Adler-32 fails) ---------------------
    bad = bytearray(block)
    bad[0x20 + 1 + 0x2000] ^= 0x5A
    run_gate('corrupted stream', rom, bytes(bad))

    # ---- 6. negative control: wrong tag ------------------------------------------------------
    other = b'dlXd' + block[4:]
    run_gate('wrong tag', rom, other)

    # ---- 7. second stage: downLdrSumCheckForOuter inside the started downLoad.bin ------------
    #        hdr[0x10] == 0 && hdr[0x49] == 1 selects a sum of little-endian 16-bit words, otherwise a
    #        plain byte sum; the result is compared (cmpw/bne @0xDC89C) with hdr[0x54..0x57].
    small = zlib.decompress(block[0x21:0x21 + size - 3])
    assert hashlib.sha256(small).hexdigest().startswith('f470f097')
    m = MiniOS(rom, block)
    m.uc.mem_write(LOAD_ADDR, small)            # what stage 1 has just started at 0x10000
    data = bin_[0x1D41CE4:0x1D41CE4 + 0x10000]  # first 64 KiB of the controller main image

    def outer(label, blob, expected, mode):
        hdr = bytearray(0x60)
        hdr[0x10] = 0
        hdr[0x49] = 1 if mode == 'le16' else 0
        hdr[0x54:0x58] = struct.pack('>I', expected & 0xffffffff)
        m.uc.mem_write(HDR_BUF, bytes(hdr))
        m.uc.mem_write(DATA_BUF, blob + b'\x00')
        log('')
        log('[%s] hdr[%#x]=%d hdr[%#x]=%d expected=0x%08x len=0x%x' % (
            label, 0x10, hdr[0x10], 0x49, hdr[0x49], expected, len(blob)))
        r3, why = m.call(A_OUTER, (HDR_BUF, 0x100, len(blob)))
        log('  return| downLdrSumCheckForOuter -> %d  (%s)' % (
            struct.unpack('>i', struct.pack('>I', r3))[0], why))
        return r3

    le16 = lambda b: sum(struct.unpack('<%dH' % (len(b) // 2), b))
    byt = lambda b: sum(b)
    log('')
    log('== stage 2: downLdrSumCheckForOuter @0x%08x in downLoad.bin loaded at 0x%08x ==' % (A_OUTER, LOAD_ADDR))
    outer('shipped data, byte mode', data, byt(data), 'byte')
    outer('shipped data, le16 mode', data, le16(data), 'le16')
    bad = data[:0x2000] + bytes([data[0x2000] ^ 0x5A]) + data[0x2001:]
    outer('tampered data, old sum', bad, le16(data), 'le16')
    outer('tampered data, sum recomputed by attacker', bad, le16(bad), 'le16')


if __name__ == '__main__':
    main()
