#!/usr/bin/env python3
"""B10-27 - run the vendor's own image gates of Orion Networks A28F NOS 4.15.1584 under Unicorn.

Emulation: function-level, Unicorn Engine 2.1.4 (QEMU TCG core), MIPS32 big-endian.
The vendor code bytes are mapped unmodified; only the entry of each environment function
(printf / read / log) is replaced in emulated RAM by `jr $ra` and modelled by a Python hook.
Nothing from the firmware is written to disk or executed natively.

usage: python3 -I emu_gates.py <work_dir> [all|boot|nos]

  <work_dir>/images/Bootstrap.bin   bootstrap image (poc/unpack.py)
  <work_dir>/images/NOS.bin          NOS VxWorks ELF    (poc/unpack.py)
  <work_dir>/package/NOS_*           genuine upgrade member
  <work_dir>/forged/*.img            forged members    (poc/forge_image.py)

Gates executed:
  1. bootstrap loader  0x8350B790 (flash:/system_boot.Z -> read header -> magic -> CRC -> zlib)
     RAM_LOW/RAM_HIGH are emulation assumptions (0x80100000 / 0x82000000, device has 128 MiB RAM).
  2. NOS extOamFileCrcCheck 0x8049EA10 (the NOS copy of the additive checksum for this container; called by the
     802.3ah "extended OAM" file-write receive state machine at 0x804A19D4 for file type 2), with the
     image split into fragments held in a VxWorks list (lstFirst 0x803547B4 / lstNext 0x80354804 run
     unmodified; NODE {next, prev, data, len}).
The vendor code is NOT patched on disk; modelled function entries are rewritten only in emulated RAM.
exit status: 0 = all cases emulated (read the verdict from the table), 2 = harness error.
"""
import re
import struct
import sys
import time
from pathlib import Path

from unicorn import Uc, UcError, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_BIG_ENDIAN, UC_HOOK_CODE
from unicorn.mips_const import (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3,
                                UC_MIPS_REG_V0, UC_MIPS_REG_RA, UC_MIPS_REG_SP, UC_MIPS_REG_PC,
                                UC_MIPS_REG_FP)

MASK = 0x1FFFFFFF                       # kseg0: VA 0x8xxxxxxx -> PA 0x0xxxxxxx
STOP = 0x80000200                       # `j STOP` sentinel, emu_start(until=STOP) ends here
STUB_BASE = 0x80000100                  # modelled functions (`jr $ra; nop`) live here
DATA_BASE = 0x80000300
STACK_TOP = 0x8004FFF0
CHUNK = 200000                          # instructions per emu_start() call (avoids TB chaining)

# bootstrap image (flat, load base 0x83500000)
BOOT_BASE = 0x83500000
LOADER, CRC_FN, PRINTF, READ = 0x8350B790, 0x8350F468, 0x8358F8F4, 0x83591148
ERRNO, MEMPTR, DECOMP = 0x8358E0A8, 0x835D521C, 0x835A29D0
RAM_LOW, RAM_HIGH = 0x80100000, 0x82000000

# NOS image (ELF32)
EXT_CRC, LOG, LOG2 = 0x8049EA10, 0x808FB6D0, 0x802A5740
LIST_BASE, FRAG_BASE = 0x81880000, 0x82000000


def s32(x):
    return x - (1 << 32) if x & 0x80000000 else x


def align(n, a=0x1000):
    return (n + a - 1) // a * a


def mini_format(fmt, args):
    out, ai, i = [], 0, 0
    while i < len(fmt):
        c = fmt[i]
        if c != '%':
            out.append(c)
            i += 1
            continue
        m = re.match(r'%([-+ #0]*)(\d*)(?:\.(\d+))?([diouxXcs%])', fmt[i:])
        if not m:
            out.append(c)
            i += 1
            continue
        flags, width, prec, conv = m.groups()
        i += len(m.group(0))
        if conv == '%':
            out.append('%')
            continue
        a = args[ai] if ai < len(args) else 0
        ai += 1
        if conv == 's':
            out.append(a if isinstance(a, str) else '')
        elif conv in 'di':
            out.append(('%s%s%s' % (flags, width, 'd')) % s32(a))
        elif conv == 'c':
            out.append(chr(a & 0xFF))
        else:
            out.append(('%s%s%s' % (flags, width, conv)) % a)
    return ''.join(out)


class Machine:
    def __init__(self):
        uc = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_BIG_ENDIAN)
        uc.mem_map(0x00000000, 0x1000)                  # VA 0x80000000: sentinel, stubs, data
        uc.mem_map(0x00040000, 0x10000)                 # VA 0x80040000: stack
        uc.mem_write(STOP & MASK, struct.pack('>II', 0x08000000 | (STOP >> 2), 0))   # j STOP; nop
        self.uc, self.cbs, self.stopped, self.console, self.error = uc, {}, None, [], None
        self.next_stub = STUB_BASE
        self.next_data = DATA_BASE

    def _dispatch(self, uc, address, size, ud):
        cb = self.cbs.get(address)
        if cb:
            cb(uc)

    def _hook(self, va):
        self.uc.hook_add(UC_HOOK_CODE, self._dispatch, begin=va, end=va)

    def map(self, va, size):
        self.uc.mem_map(va & MASK, align(size))

    def write(self, va, data):
        self.uc.mem_write(va & MASK, bytes(data))

    def read(self, va, n):
        return bytes(self.uc.mem_read(va & MASK, n))

    def cstr(self, va, maxlen=512):
        b = self.read(va, maxlen)
        return b.split(b'\0', 1)[0].decode('latin-1')

    def data(self, payload):
        """store a host-side blob in emulated memory, return its VA"""
        va = self.next_data
        self.next_data = (va + len(payload) + 15) & ~15
        assert self.next_data < 0x80040000, 'stub data area full'
        self.write(va, payload)
        return va

    def model(self, va, cb):                            # replace function entry by `jr $ra`
        self.write(va, struct.pack('>II', 0x03E00008, 0))
        self.cbs[va] = cb
        self._hook(va)

    def marker(self, va, cb=None):                      # observe an address, do not modify it
        self.cbs[va] = cb
        self._hook(va)

    def stop_at(self, uc):
        self.stopped = self.uc.reg_read(UC_MIPS_REG_PC)
        self.uc.reg_write(UC_MIPS_REG_PC, STOP)

    def printf(self, uc):                               # int printf(const char *fmt, ...)
        args = [uc.reg_read(r) for r in (UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3)]
        sp = uc.reg_read(UC_MIPS_REG_SP)
        args += list(struct.unpack('>4I', self.read(sp + 16, 16)))
        text = mini_format(self.cstr(uc.reg_read(UC_MIPS_REG_A0)), args)
        self.console.append(text)
        uc.reg_write(UC_MIPS_REG_V0, len(text))

    def log(self, uc):                                  # void log(module, level, fmt, arg...)
        fmt = self.cstr(uc.reg_read(UC_MIPS_REG_A2))
        sp = uc.reg_read(UC_MIPS_REG_SP)
        args = [uc.reg_read(UC_MIPS_REG_A3)] + list(struct.unpack('>4I', self.read(sp + 16, 16)))
        self.console.append(mini_format(fmt, args))
        uc.reg_write(UC_MIPS_REG_V0, 0)

    def run(self, entry, a0, a1=0, a2=0, a3=0):
        uc = self.uc
        uc.reg_write(UC_MIPS_REG_SP, STACK_TOP)
        uc.reg_write(UC_MIPS_REG_RA, STOP)
        for r, v in ((UC_MIPS_REG_A0, a0), (UC_MIPS_REG_A1, a1), (UC_MIPS_REG_A2, a2), (UC_MIPS_REG_A3, a3)):
            uc.reg_write(r, v)
        pc, n = entry, 0
        t0 = time.time()
        while True:
            try:
                uc.emu_start(pc, STOP, count=CHUNK)
            except UcError as e:
                self.error = f'{e!r} at PC=0x{uc.reg_read(UC_MIPS_REG_PC):08X}'
                break
            pc = uc.reg_read(UC_MIPS_REG_PC)
            n += CHUNK
            if self.stopped is not None or pc == STOP:
                break
        self.instructions, self.seconds = n, time.time() - t0
        self.ret = uc.reg_read(UC_MIPS_REG_V0) if self.stopped is None else None
        return self


def show_console(m, indent='      | '):
    text = ''.join(m.console).replace('\r\n', '\n').replace('\r', '\n').strip('\n')
    for line in text.split('\n'):
        if line.strip():
            print(indent + line.rstrip())


def run_bootstrap(boot, image, label, fd_name=b'flash:/system_boot.Z'):
    m = Machine()
    uc = m.uc
    m.map(BOOT_BASE, len(boot))
    m.write(BOOT_BASE, boot)
    m.map(RAM_LOW, RAM_HIGH - RAM_LOW)
    state = {'pos': 0, 'reads': 0}

    def rd(uc):
        n = uc.reg_read(UC_MIPS_REG_A2)
        chunk = image[state['pos']:state['pos'] + n]
        m.write(uc.reg_read(UC_MIPS_REG_A1), chunk)
        state['pos'] += len(chunk)
        state['reads'] += 1
        uc.reg_write(UC_MIPS_REG_V0, len(chunk))

    def bounds(uc):                                     # what the device stores at [0x835D521C]
        uc.reg_write(UC_MIPS_REG_V0, RAM_LOW if uc.reg_read(UC_MIPS_REG_A0) == 1 else RAM_HIGH)

    def crc_args(uc):
        state['crc_args'] = (uc.reg_read(UC_MIPS_REG_A0), uc.reg_read(UC_MIPS_REG_A1))

    m.model(PRINTF, m.printf)
    m.model(READ, rd)
    m.model(ERRNO, lambda uc: uc.reg_write(UC_MIPS_REG_V0, 5))
    stub = m.next_stub
    m.next_stub += 16
    m.model(stub, bounds)
    m.write(MEMPTR, struct.pack('>I', stub))
    m.marker(CRC_FN, crc_args)
    m.marker(DECOMP, lambda uc: (state.__setitem__('decomp', tuple(uc.reg_read(r) for r in (
        UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2))), m.stop_at(uc)))
    m.run(LOADER, 3, m.data(fd_name + b'\0'))
    print(f'[bootstrap loader 0x{LOADER:08X}] {label}  ({len(image):,} bytes)')
    show_console(m)
    if m.error:
        print(f'      !! harness error: {m.error}')
        return 'ERROR'
    if state.get('decomp'):
        print(f'      -> GATE PASSED: reached zlib decompressor entry 0x{DECOMP:08X}')
        print(f'         (src=0x{state["decomp"][0]:08X} dst=0x{state["decomp"][1]:08X} len=0x{state["decomp"][2]:X})')
        return 'ACCEPTED'
    print(f'      -> GATE FAILED: loader returned {s32(m.ret)} before the decompressor')
    return 'REJECTED'


def run_extoam(nos, image, frag, label):
    m = Machine()
    uc = m.uc
    m.map(0x80100000, 0x1690000)             # PT_LOAD spans 0x80100000..0x8178452C
    for seg in nos_segments(nos):
        m.write(seg[0], seg[1])
    m.map(LIST_BASE, 0x80000)
    m.map(FRAG_BASE, align(len(image)) + 0x1000)
    m.write(FRAG_BASE, image)
    frags = [image[i:i + frag] for i in range(0, len(image), frag)]
    nodes = []
    for i, f in enumerate(frags):
        node = LIST_BASE + 16 * i
        m.write(node + 8, struct.pack('>II', FRAG_BASE + i * frag, len(f)))
        nodes.append(node)
    for i, node in enumerate(nodes):                    # VxWorks lstNext() = lw v0,0(node): NODE {next, prev, data, len}
        m.write(node, struct.pack(">II", nodes[i + 1] if i + 1 < len(nodes) else 0, nodes[i - 1] if i else 0))
    lst = m.data(struct.pack('>III', nodes[0], nodes[-1], len(nodes)))
    seen = {'crc': False, 'sum': None}

    def crc_mark(uc):
        seen['crc'] = True                                   # success branch `sw $zero,0x28($fp)`

    def at_compare(uc):
        seen['sum'] = struct.unpack('>I', m.read(uc.reg_read(UC_MIPS_REG_FP) + 0x10, 4))[0]

    m.model(LOG, m.log)
    m.model(LOG2, lambda uc: (m.console.append(m.cstr(uc.reg_read(UC_MIPS_REG_A0))), uc.reg_write(UC_MIPS_REG_V0, 0)))
    m.marker(0x8049ED84, crc_mark)                      # `sw $zero, 0x28($fp)` = success branch
    m.marker(0x8049ED30, at_compare)                    # final compare
    m.run(EXT_CRC, lst)
    stored = struct.unpack_from('>I', image, 0x1C)[0]
    print(f'[NOS extOamFileCrcCheck 0x{EXT_CRC:08X}] {label}')
    print(f'      image: {len(image):,} bytes, {len(frags):,} fragment(s) of {frag:,} bytes')
    show_console(m)
    if m.error:
        print(f'      !! harness error: {m.error}')
        return 'ERROR'
    rc = s32(m.ret)
    print(f'      -> sum accumulated by the vendor loop = 0x{seen["sum"]:08X}; hdr[0x1C] = 0x{stored:08X}')
    print(f'      -> return value {rc}')
    return 'ACCEPTED (log "CRC OK")' if rc == 0 and seen['crc'] else ('ERROR' if rc == 0 else 'REJECTED')


def nos_segments(elf):
    phoff, phentsize, phnum = struct.unpack_from('>I', elf, 28)[0], struct.unpack_from('>H', elf, 42)[0], \
        struct.unpack_from('>H', elf, 44)[0]
    segs = []
    for i in range(phnum):
        p_type, p_off, p_va, _, p_filesz = struct.unpack_from('>IIIII', elf, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_va, elf[p_off:p_off + p_filesz]))
    return segs


def main():
    work = Path(sys.argv[1])
    only = sys.argv[2] if len(sys.argv) > 2 else 'all'      # all | boot | nos
    boot = (work / 'images' / 'Bootstrap.bin').read_bytes()
    nos = (work / 'images' / 'NOS.bin').read_bytes()
    genuine = next((work / 'package').glob('NOS_*')).read_bytes()
    forged = {k: (work / 'forged' / f'forged_{k}.img').read_bytes() for k in ('unsigned', 'signed', 'nofix')}
    print(f'Unicorn function-level emulation of the vendor image gates (B10-27, MIPS32 BE)')
    print(f'  Bootstrap.bin {len(boot):,} bytes @0x{BOOT_BASE:08X}; NOS.bin {len(nos):,} bytes (ELF32)')
    print(f'  modelled (entry replaced by jr $ra in emulated RAM only):')
    print(f'    bootstrap printf 0x{PRINTF:08X}, read 0x{READ:08X}, errno 0x{ERRNO:08X}, '
          f'RAM bounds [0x{MEMPTR:08X}]')
    print(f'    NOS log 0x{LOG:08X}, 0x{LOG2:08X};  RAM_LOW=0x{RAM_LOW:08X} RAM_HIGH=0x{RAM_HIGH:08X} (assumed)')
    print(f'  run: ~/.conda/envs/iotverify/bin/python -I poc/emu/emu_gates.py <work>')
    results = []

    print('\n=== 1. bootstrap (boot-time gate, final arbiter before the image is decompressed and run) ===')
    cases = [
        ('genuine vendor NOS member', genuine),
        ('patched member, checksum field left stale (negative control)', forged['nofix']),
        ('patched member, checksum recomputed = unsigned byte sum', forged['unsigned']),
        ('patched member, checksum = signed byte sum', forged['signed']),
        ('genuine member with ONE flipped payload byte (corruption)', flip(genuine)),
    ]
    for label, img in cases if only in ('all', 'boot') else []:
        results.append(('bootstrap 0x8350B790', label, run_bootstrap(boot, img, label)))

    print('\n=== 2. NOS extOamFileCrcCheck (extended-OAM file receive; magic + SIGNED additive byte sum) ===')
    cases = [
        ('genuine vendor member', genuine, 1024),
        ('genuine vendor member', genuine, len(genuine)),
        ('patched member, checksum = unsigned byte sum (bootable)', forged['unsigned'], 1024),
        ('patched member, checksum = signed byte sum', forged['signed'], 1024),
        ('patched member, checksum field left stale', forged['nofix'], 1024),
    ]
    for label, img, frag in cases if only in ('all', 'nos') else []:
        results.append(('NOS 0x8049EA10', label, run_extoam(nos, img, frag, label)))

    print('\n=== summary ===')
    for where, label, res in results:
        print(f'{where:<22} {res:<24} {label}')
    bad = [r for r in results if r[2] == 'ERROR']
    print(f'\n{len(results)} case(s) emulated, {len(bad)} harness error(s)')
    sys.exit(2 if bad else 0)


def flip(image):
    b = bytearray(image)
    b[len(b) // 2] ^= 0x01
    return bytes(b)


if __name__ == '__main__':
    main()
