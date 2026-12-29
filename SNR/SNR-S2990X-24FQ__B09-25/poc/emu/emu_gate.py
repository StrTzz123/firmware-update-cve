#!/usr/bin/env python3
"""B09-25 level-2 check: run the vendor's own image gate of `nos` (ARM BE8) under Unicorn.

The vendor binary is not patched.  Its PT_LOAD segments are mapped at their own virtual addresses,
CPSR.E=1 gives BE8 semantics (little-endian instructions, big-endian data).  Each test calls
fsFileValidCheck (0x00EB2CA8) with the ABI that fsImplWrite uses at 0x00EB360C:

    r0 = check flags   r1 = file-format record   r2 = char **pbuf   r3 = int *plen

* the format record is the vendor's own optRuleTbl[7] entry for "*.img" (nos .data 0x02A64608+0x134),
  read from the mapped binary: type 0, flags 0x13, magic "nos.img";
* the check flags are derived from the caller's write flags exactly as fsImplWrite does at
  0x00EB35B4-0x00EB35D8:  write_flags & 4  ->  fmt->flags,  else 0.  The format record's own flag
  0x10 always runs the pkg/length dispatch; check-flag bits 1 and 2 add the magic and marker tests.
  writeLocalFile passes 0xFFFFFFFF for a new file (0x00A7B584) and 0xFFFFFFFB when a file is
  overwritten (0x00A7B4E4; loadWriteFiletoFlash 0x009CB96C passes the same);
* the project marker (*0x02A62CB0) is what drvOsInit stores for board type 0x18e ("rcEC@@arXY",
  0x00E934BC); the stock R1.0 image carries this marker at 0x60.

lr is an unmapped address, so the return stops with UC_ERR_FETCH_UNMAPPED and r0 is the result.
A read hook records which bytes of the test image the gate actually looked at.

usage: emu_gate.py --work <_work> [--forged-bootable <img>] [--rev R1]
"""
import argparse, hashlib, struct, sys
from pathlib import Path
from unicorn import (Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_PROT_ALL, UcError, UC_HOOK_MEM_READ, UC_HOOK_CODE,
                     UC_ERR_FETCH_UNMAPPED, __version__)
from unicorn.arm_const import UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
from unicorn.arm_const import UC_ARM_REG_SP, UC_ARM_REG_LR, UC_ARM_REG_PC, UC_ARM_REG_CPSR
from elftools.elf.elffile import ELFFile

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from forge_image import forge_minimal  # noqa: E402

FS_FILE_VALID_CHECK = 0x00EB2CA8
IS_IMG_PKG = 0x00EB5338
IMG_FMT = 0x02A64608 + 0x134           # optRuleTbl[7] (*.img) + 0x134: the format record fsFileOptGet returns
MARKER_PTR = 0x02A62CB0                # drvOsInit: expected marker for *.img when check flag 2 is set
RET_MAGIC = 0x00001000                 # unmapped: the return lands here and stops
STACK = (0x7FF00000, 0x7FF80000)       # 1 MiB stack
VARS, STR = STACK[0] + 0x400, STACK[0] + 0x800
IMG = 0x10000000


def sha(b):
    return hashlib.sha256(b).hexdigest()


class Gate:
    def __init__(self, nos):
        self.uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
        with open(nos, 'rb') as f:
            elf = ELFFile(f)
            for s in elf.iter_segments():
                if s['p_type'] != 'PT_LOAD':
                    continue
                lo = s['p_vaddr'] & ~0xfff
                hi = (s['p_vaddr'] + s['p_memsz'] + 0xfff) & ~0xfff
                self.uc.mem_map(lo, hi - lo, UC_PROT_ALL)
                self.uc.mem_write(s['p_vaddr'], s.data())
        self.uc.mem_map(*STACK, UC_PROT_ALL)
        self.uc.mem_map(IMG, 0x4000000, UC_PROT_ALL)
        self.reads, self.path = [], []
        for name, addr, size in (('fsFileValidCheck', FS_FILE_VALID_CHECK, 1784), ('isImgPkg', IS_IMG_PKG, 88),
                                 ('fsImgPkgCheck', 0x00EB6034, 336), ('fsSinglePkgCheck', 0x00EB6AC4, 164),
                                 ('fsRomPkgCheck', 0x00EB62BC, 336), ('isRomPkg', 0x00EB640C, 92),
                                 ('fsFileVerCheck', 0x00EB247C, 1)):
            self.uc.hook_add(UC_HOOK_CODE, self._code, user_data=name, begin=addr, end=addr + max(size, 4) - 1)
        self.uc.hook_add(UC_HOOK_CODE, self._plt, begin=0x495AD4, end=0x4965DF)   # .plt

    def fmt(self):
        m = self.uc.mem_read
        return (struct.unpack('>I', m(IMG_FMT, 4))[0], struct.unpack('>I', m(IMG_FMT + 8, 4))[0],
                struct.unpack('>I', m(IMG_FMT + 0xc, 4))[0], bytes(m(IMG_FMT + 0x14, 0x64)).split(b'\0')[0],
                struct.unpack('>I', m(IMG_FMT + 0x78, 4))[0])

    def _code(self, uc, addr, size, name):
        if not self.path or self.path[-1] != name:
            self.path.append(name)

    def _plt(self, uc, addr, size, unused):
        # .plt call (0x495ad4-0x4965e0): a shared-library function such as the log printf used on the
        # failure paths.  Without the runtime loader its GOT slot is unresolved, so behave like
        # printf() returning 0.  No check result is produced inside the PLT.
        self.plt_calls.append(addr)
        uc.reg_write(UC_ARM_REG_R0, 0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def _read(self, uc, access, address, size, value, unused):
        self.reads.append((address - IMG, size))

    def marker(self, text):
        self.uc.mem_write(STR, text + b'\0')
        self.uc.mem_write(MARKER_PTR, struct.pack('>I', STR))

    def call(self, write_flags, image, length, check_override=None):
        uc = self.uc
        uc.mem_write(IMG, image)
        check = struct.unpack('>I', uc.mem_read(IMG_FMT + 8, 4))[0] if write_flags & 4 else 0   # fsImplWrite
        if check_override is not None:
            check = check_override
        uc.reg_write(UC_ARM_REG_CPSR, 0x10 | 0x200)      # user mode, ARM state, E=1: big-endian data (BE8)
        uc.reg_write(UC_ARM_REG_SP, STACK[1] - 0x100)
        uc.reg_write(UC_ARM_REG_LR, RET_MAGIC)
        for r, v in ((UC_ARM_REG_R0, check), (UC_ARM_REG_R1, IMG_FMT), (UC_ARM_REG_R2, VARS), (UC_ARM_REG_R3, VARS + 4)):
            uc.reg_write(r, v)
        uc.mem_write(VARS, struct.pack('>II', IMG, length))
        self.reads, self.path, self.plt_calls = [], [], []
        h = uc.hook_add(UC_HOOK_MEM_READ, self._read, begin=IMG, end=IMG + len(image) - 1)
        returned = False
        try:
            uc.emu_start(FS_FILE_VALID_CHECK, 0, count=200000)
        except UcError as e:
            returned = e.errno == UC_ERR_FETCH_UNMAPPED and uc.reg_read(UC_ARM_REG_PC) == RET_MAGIC
        if uc.reg_read(UC_ARM_REG_PC) != RET_MAGIC or not returned:
            raise SystemExit('the gate did not return to the caller: pc=%#x' % uc.reg_read(UC_ARM_REG_PC))
        uc.hook_del(h)
        r0 = uc.reg_read(UC_ARM_REG_R0)
        if r0 & 0x80000000:
            r0 -= 1 << 32
        offs = []
        for o, s in sorted(set(self.reads)):
            r = '%d-%d' % (o, o + s - 1) if s > 1 else str(o)
            offs.append(r)
        callees = []
        for q in self.path:                       # callees in call order, the returns into the gate dropped
            if q != 'fsFileValidCheck' and (not callees or callees[-1] != q):
                callees.append(q)
        return r0, ','.join(offs) or 'none', ' > '.join(callees) or 'none', len(self.plt_calls), check

    def call_is_img_pkg(self, image):
        uc = self.uc
        uc.mem_write(IMG, image)
        uc.reg_write(UC_ARM_REG_CPSR, 0x10 | 0x200)
        uc.reg_write(UC_ARM_REG_SP, STACK[1] - 0x100)
        uc.reg_write(UC_ARM_REG_LR, RET_MAGIC)
        uc.reg_write(UC_ARM_REG_R0, IMG)
        self.reads = []
        h = uc.hook_add(UC_HOOK_MEM_READ, self._read, begin=IMG, end=IMG + len(image) - 1)
        try:
            uc.emu_start(IS_IMG_PKG, 0, count=20000)
        except UcError as e:
            if not (e.errno == UC_ERR_FETCH_UNMAPPED and uc.reg_read(UC_ARM_REG_PC) == RET_MAGIC):
                raise SystemExit('isImgPkg did not return')
        uc.hook_del(h)
        return uc.reg_read(UC_ARM_REG_R0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--work', required=True)
    ap.add_argument('--rev', default='R1')
    ap.add_argument('--forged-bootable', help='image made by forge_image.py (patched initramfs)')
    a = ap.parse_args()
    work = Path(a.work).resolve()
    rev = work / a.rev
    img, = (work / 'fw').glob('*/SNR-S2990X-24FQ_%s.0_*.img' % a.rev)
    stock = img.read_bytes()
    nos = rev / 'nos'
    g = Gate(nos)
    typ, fflags, foff, magic, moff = g.fmt()
    print('engine     : unicorn %s, UC_ARCH_ARM, CPSR=0x210 (ARM state, E=1 = BE8 data like the device)' % __version__)
    print('vendor nos : %s/nos.lzma decompressed, %d bytes (mapped, not patched)' % (a.rev, nos.stat().st_size))
    print('nos sha256 : %s' % sha(nos.read_bytes()))
    print('gate       : fsFileValidCheck @ %#010x, called by fsImplWrite @ %#010x with (flags, fmt, &buf, &len)'
          % (FS_FILE_VALID_CHECK, 0x00EB360C))
    print('fmt record : vendor .data optRuleTbl[7] @ %#010x for "*.img": type=%d flags=%#x magic=%s magicOff=%d'
          % (IMG_FMT, typ, fflags, magic.decode(), moff))
    print('check flags: fmt->flags when the write flags have bit 2, else 0 (fsImplWrite %#010x-%#010x)'
          % (0x00EB35B4, 0x00EB35D8))
    print('             0 = no magic/marker test; flag 0x10 of the format record keeps the length check')
    print('             writeLocalFile: 0xFFFFFFFF new file (%#010x), 0xFFFFFFFB overwrite (%#010x)'
          % (0x00A7B584, 0x00A7B4E4))
    print('marker     : *%#010x = what drvOsInit stores for board type 0x18e: %r (image offset 0x60)'
          % (MARKER_PTR, stock[0x60:0x6a]))
    print('image      : %s, %d bytes' % (img.name, len(stock)))
    print('image sha256: %s' % sha(stock))
    print('header    : [0:8]=%r [8:12]=%s [12:16]=%s [16:20]=%s [0x60:0x6a]=%r'
          % (stock[:8], stock[8:12].hex(), stock[12:16].hex(), stock[16:20].hex(), stock[0x60:0x6a]))
    print()
    n = 0x30000
    body = (b'ATTACKER-CONTROLLED IMAGE BODY ' * 9000)[:n - 0x100]
    forged = forge_minimal(stock, body)              # vendor 256-byte header + attacker bytes
    badmagic = bytearray(forged)
    badmagic[6] = ord('X')
    nomark = bytearray(forged)
    nomark[0x60:0x6a] = b'\0' * 10
    raw = bytearray((b'NO VENDOR HEADER AT ALL - ONLY ATTACKER BYTES ' * 16)[:0x200])
    raw2 = bytearray(raw)
    raw2[0xc:0x10] = b'\0' * 4                    # big-endian length field 0: 512 >= 0 + 16
    raw = bytes(raw)
    pkg = bytearray(stock[:0x40])
    pkg[4:8] = b'pkg\0'
    bootable = Path(a.forged_bootable).read_bytes() if a.forged_bootable else None
    NEW, OVER, M = 0xFFFFFFFF, 0xFFFFFFFB, b'rcEC@@arXY'
    tests = [
        # (write flags, image, len, marker, check override, expected result, description)
        (NEW, stock, len(stock), M, None, 0, 'new file, stock image'),
        (NEW, stock, len(stock) - 1, M, None, -42, 'new file, stock image truncated by 1 byte'),
        (NEW, bytes(forged), len(forged), M, None, 0, 'new file, forged = vendor header + %d attacker bytes' % (n - 0x100)),
        (NEW, bytes(badmagic), len(badmagic), M, None, -33, 'new file, forged image with magic "nos.imX"'),
        (NEW, bytes(nomark), len(nomark), M, None, -31, 'new file, forged image with marker @0x60 blanked'),
        (NEW, bytes(forged), len(forged), M, 0x1f, 0, 'new file, same forged image, all 5 check families forced on'),
        (OVER, raw, len(raw), M, None, -42, 'overwrite, %d raw attacker bytes, length field left as is' % len(raw)),
        (OVER, bytes(raw2), len(raw2), M, None, 0, 'overwrite, same raw bytes, only the length field @0xC zeroed'),
        (OVER, stock, len(stock) - 1, M, None, -42, 'overwrite, stock image truncated by 1 byte (no magic/marker test)'),
    ]
    if bootable is not None:
        tests.insert(3, (NEW, bootable, len(bootable), M, None, 0, 'new file, bootable forged image (initramfs patched)'))
    print('isImgPkg   stock header, u32 @+4 = %r -> %d = not a pkg container (single image)'
          % (stock[4:8], g.call_is_img_pkg(stock[:0x200])))
    print('isImgPkg   same header with "pkg\\0" @+4 -> %d = pkg container' % g.call_is_img_pkg(bytes(pkg)))
    if bootable is not None:
        print('forged     : bootable image made by forge_image.py, %d bytes (same size as the stock image)' % len(bootable))
        print('forged sha256: %s' % sha(bootable))
    ok = True
    for write_flags, data, length, marker, override, expect, desc in tests:
        g.marker(marker)
        r0, offs, path, stubs, check = g.call(write_flags, data, length, override)
        ok &= r0 == expect
        print('write 0x%08x  %s' % (write_flags, desc))
        print('  -> %s   (check flags %#x)' % ('accepted (0)' if r0 == 0 else 'rejected (%d)' % r0, check))
        print('  path:      %s' % path)
        print('  bytes read: %s%s' % (offs, '' if r0 == expect else '   ** UNEXPECTED: expected %d **' % expect))
        if stubs:
            print('  note:      %d log call(s) into .plt stubbed (see docstring)' % stubs)
    print()
    print('RESULT: %s' % ('gate matches the static analysis: magic, marker and length only; no digest or signature is checked'
                          if ok else 'MISMATCH - see above'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
