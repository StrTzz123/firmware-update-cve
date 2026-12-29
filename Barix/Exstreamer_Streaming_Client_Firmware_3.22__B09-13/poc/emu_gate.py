"""Function-level emulation (Unicorn, x86 16-bit real mode) of Barix's own update gates.

The vendor instructions are executed unmodified; only the surroundings are modelled:
  * CS=1000h with the unmodified module image (UNIFULL.SPB, or rupdate.rom in part 3) at linear
    10000h, so that IP == file offset.
  * DS=SS=3000h holding the bootloader data image (SPB bytes from file offset 0AB86h; this base
    resolves the format-string offsets 1306h/1319h/132Bh/1366h used by the code below).
  * The image under test is placed at segment 4000h and registered in the download segment word
    [06d74h], which is what the download code leaves behind before it reaches the gates.
  * Hooks only record control flow reaching callees (flash routine 4d9bh, TFTP error sender
    0ac95h, delay 76a8h, reset 033dh); nothing is patched in guest memory.

Gates (file offsets in update_rescue/UNIFULL.SPB unless stated):
  A  ae03h        the only integrity routine: 16-bit additive sum over 16*word0 bytes (AX==0: ok)
  B  2708h..275bh HTTP POST upload handler 0x2209h..0x2944h (WEB_lStorePostFile): after the first
                 block has been staged in RAM, type-tag test (error 7) and checksum test (error 8)
  C  2917h..2932h same handler, end of the upload: final checksum before "call 4d9bh"
  D  6f14h..6f40h TFTP receive completion: checksum (copy at 6f54h) before "call 4d9bh"

usage: python -I emu_gate.py <kit_dir> <transcript.txt>
"""
import hashlib
import struct
import sys
from pathlib import Path

from unicorn import Uc, UC_ARCH_X86, UC_MODE_16, UC_HOOK_CODE
from unicorn.x86_const import (UC_X86_REG_AX, UC_X86_REG_BP, UC_X86_REG_CS, UC_X86_REG_DS,
                               UC_X86_REG_IP, UC_X86_REG_SP, UC_X86_REG_SS)

kit = Path(sys.argv[1])
out = open(sys.argv[2], 'w')
spb = (kit / 'update_rescue/UNIFULL.SPB').read_bytes()
assert len(spb) == 0xf800

CODE = 0x10000          # CS=1000h, IP == file offset
DATA = 0x30000          # DS=SS=3000h
DATA_BASE = 0xab86      # file offset mapped to DS:0000
IMG_SEG = 0x4000
IMG = IMG_SEG << 4
TRAMPOLINE = 0x4d9b     # banked flash routine: only reached for an accepted image


def say(*a):
    s = ' '.join(str(x) for x in a)
    assert len(s) <= 112, s
    print(s)
    out.write(s + '\n')


def word_sum(b, rng):
    """Reference model of the routine at 0ae03 (used by the attacker to re-forge the checksum)."""
    z = bytearray(b[:rng]) + bytearray(max(0, rng - len(b)))
    z[14:16] = b'\0\0'
    return (-sum(struct.unpack_from('<%dH' % (rng // 2), z, 0))) & 0xffff


def forge(src, patch_off, patch, fix_checksum):
    """Attacker step: change payload bytes and (optionally) store the negated word sum at +14."""
    b = bytearray(src)
    b[patch_off:patch_off + len(patch)] = patch
    if fix_checksum:
        struct.pack_into('<H', b, 14, word_sum(b, 16 * struct.unpack_from('<H', b, 0)[0]))
    return bytes(b)


class Machine:
    # [bp-40h] = expected type in file byte order ("2K" = 4b32h, "AU" = 5541h; see 0x2728);
    # [07204h] = same value byte-swapped (324bh), the form used by the TFTP/HEX loaders.
    def __init__(self, image, module=spb, expected_type=0x4b32, configured_type=0x324b):
        self.module = module
        self.uc = Uc(UC_ARCH_X86, UC_MODE_16)
        uc = self.uc
        uc.mem_map(0, 0x80000)
        uc.mem_write(CODE, module)
        uc.mem_write(DATA, module[DATA_BASE:])
        uc.mem_write(IMG, image[:0x10000])
        uc.reg_write(UC_X86_REG_CS, CODE >> 4)
        uc.reg_write(UC_X86_REG_DS, DATA >> 4)
        uc.reg_write(UC_X86_REG_SS, DATA >> 4)
        uc.reg_write(UC_X86_REG_SP, 0x6f00)
        uc.reg_write(UC_X86_REG_BP, 0x7000)
        self.w16(0x6d74, IMG_SEG)          # download segment word
        self.w16(0x7204, configured_type)  # type expected by the session (0 = no type test)
        self.w16(0x7000 - 0x40, expected_type)
        self.events = []
        uc.hook_add(UC_HOOK_CODE, self.hook, begin=CODE, end=CODE + 0xffff)

    def w16(self, ds_off, val):
        self.uc.mem_write(DATA + ds_off, struct.pack('<H', val))

    def ret(self, nargs):
        sp = self.uc.reg_read(UC_X86_REG_SP) & 0xffff
        ret = struct.unpack('<H', self.uc.mem_read(DATA + sp, 2))[0]
        self.uc.reg_write(UC_X86_REG_SP, sp + 2 + 2 * nargs)
        self.uc.reg_write(UC_X86_REG_IP, ret)

    def hook(self, uc, addr, size, ud):
        ip = addr - CODE
        if ip == TRAMPOLINE:
            self.events.append('reached 0x4d9b (flash routine): ACCEPTED')
            uc.emu_stop()
        elif ip == 0x287b:
            bp = uc.reg_read(UC_X86_REG_BP) & 0xffff
            err = uc.mem_read(DATA + ((bp - 0x41) & 0xffff), 1)[0]
            self.events.append('error code %d' % err)
            uc.emu_stop()
        elif ip == 0x2932:
            self.events.append('skipped call 0x4d9b: REJECTED')
            uc.emu_stop()
        elif ip == 0xac95:
            self.events.append('REJECTED (TFTP error sender 0ac95h)')
            self.ret(1)
        elif ip == 0x76a8:
            self.ret(1)
        elif ip == 0x33d:
            self.events.append('then reset via 033dh')
            uc.emu_stop()

    def run(self, start):
        self.uc.reg_write(UC_X86_REG_IP, start)
        try:
            self.uc.emu_start(CODE + start, CODE + 0xfff0, count=2000000)
        except Exception as e:  # an unmodelled callee: keep going, the hooks carry the result
            self.events.append('stop: %s' % e)


def checksum_only(m, image, start):
    sp = 0x6f00
    m.uc.mem_write(DATA + sp, struct.pack('<HH', 0xfff0, IMG_SEG))   # return address, argument
    m.uc.reg_write(UC_X86_REG_SP, sp)
    m.run(start)
    return m.uc.reg_read(UC_X86_REG_AX) & 0xffff


def gate(module, image, start, frame=()):
    m = Machine(image, module)
    for off, val in frame:
        m.w16(0x7000 + off, val)
    m.run(start)
    return '; '.join(m.events) or 'no decision recorded'


say('Unicorn x86 16-bit real-mode emulation of the unmodified vendor code')
say('UNIFULL.SPB sha256 %s (%d bytes)' % (hashlib.sha256(spb).hexdigest(), len(spb)))
say('image under test: segment %04xh in [06d74h]; session expects type "2K"' % IMG_SEG)
say()
say('== 1. vendor routine 0xae03 executed on every official module image (valid <=> AX == 0)')
for name in ['update_rescue/stream.rom', 'update_rescue/rupdate.rom', 'update_rescue/fs.bin',
             'update_rescue/sg.bin', 'update_rescue/bclio.bin', 'update_rescue/xt05.bin',
             'gold_unit/FBOOT']:
    b = (kit / name).read_bytes()
    if name.endswith('FBOOT'):
        b = b[0x100:]
    w0 = struct.unpack_from('<H', b, 0)[0]
    ax = checksum_only(Machine(b), b, 0xae03)
    say('  %-26s type=%-4s bytes=%-6d word0=%-5d range=16*word0=%-6d AX=0x%04x %s' % (
        name, b[4:6].decode('latin1'), len(b), w0, 16 * w0, ax, 'valid' if ax == 0 else 'INVALID'))

say()
say('== 2. forged firmware through the gates (victim image: update_rescue/stream.rom, V03.22)')
orig = (kit / 'update_rescue/stream.rom').read_bytes()
entry = struct.unpack_from('<H', orig, 6)[0]
say('   entry point (header +6) = 0x%02x, vendor bytes there: %s' % (entry, orig[entry:entry + 4].hex(' ')))
variants = [
    ('[a] original stream.rom', orig),
    ('[b] entry patched to EB FE, checksum word left untouched', forge(orig, entry, b'\xeb\xfe', False)),
    ('[c] entry patched to EB FE and checksum word recomputed', forge(orig, entry, b'\xeb\xfe', True)),
    ('[d] control: rupdate.rom (type "UP", valid checksum) in a "2K" session',
     (kit / 'update_rescue/rupdate.rom').read_bytes()),
]
for label, img in variants:
    diff = [i for i in range(len(img)) if img[i] != orig[i]]
    say('   %s' % label)
    say('       sha256 %s' % hashlib.sha256(img).hexdigest())
    say('       header %s' % img[:16].hex(' '))
    say('       bytes that differ from vendor stream.rom: %d%s' % (
        len(diff), '' if not diff else ' (%s)' % ', '.join('+0x%x' % i for i in diff[:4])))
    say('       %-2s %-28s -> AX=0x%04x' % ('A', 'call 0xae03', checksum_only(Machine(img), img, 0xae03)))
    b_res = gate(spb, img, 0x2708, ((-0x3a, IMG_SEG), (-0x3c, 0)))
    say('       %-2s %-28s -> %s' % ('B', 'POST handler 0x2708', b_res))
    if b_res != 'error code 0':
        say('       %-2s %-28s -> not reached (header test aborted the upload)' % ('C', 'POST handler 0x2917'))
    else:
        say('       %-2s %-28s -> %s' % ('C', 'POST handler 0x2917', gate(spb, img, 0x2917, ((-0x3a, IMG_SEG),))))
    say('       %-2s %-28s -> %s' % ('D', 'TFTP path 0x6f14', gate(spb, img, 0x6f14, ((0x757e - 0x7000, 0),))))

say()
say('== 3. the updater module rupdate.rom V01.01 carries the identical routine at 0x9952')
ru = (kit / 'update_rescue/rupdate.rom').read_bytes()
say('   bytes 0x9952..0x9972 == UNIFULL.SPB 0xae03..0xae23: %s' % (ru[0x9952:0x9973] == spb[0xae03:0xae24]))
for label, img in variants[:3]:
    say('   call 0x9952, %-52s -> AX=0x%04x' % (label, checksum_only(Machine(img, ru), img, 0x9952)))
out.close()
