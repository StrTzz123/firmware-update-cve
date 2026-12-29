#!/usr/bin/env python3
"""B14-05 (TSC MF2400 / MB4S): run the vendor's own `FuseMB4S` update handler under Unicorn.

The firmware image is loaded unmodified (decoded MB4S.bin, flat ARMv5 image, base 0x20000000) and
execution starts at the vendor entry 0x2037BFF4 (skip blanks, compare with "FuseMB4S ", tail-call
0x2037C018).  Only peripheral / OS helpers are stubbed: stream getchar wrapper 0x2037BC54 (itself a call into the boot-time initialised data-source table), puts (0x2032FFBC),
LED (0x20324D80), two post-check helpers (0x2034AE30, 0x203145E4) and the NAND writer
0x2037C468, which is recorded and stops the run instead of programming flash.

usage: emu_fuse_unicorn.py <MB4S.bin> <file.NEW> [<file.NEW> ...] [--job] [--tiny]
"""
import sys, struct
from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE, UC_HOOK_MEM_FETCH_UNMAPPED, UC_HOOK_MEM_READ_UNMAPPED, UC_HOOK_MEM_WRITE_UNMAPPED, UC_HOOK_INTR
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3, UC_ARM_REG_SP,
                               UC_ARM_REG_LR, UC_ARM_REG_PC)

BASE, RAM = 0x20000000, 0x4000000
ENTRY, GETCHAR, PUTS, LED = 0x2037BFF4, 0x2037BC54, 0x2032FFBC, 0x20324D80
GETSRC = GETCHAR       # stubbed at its entry: contract = block for one byte, return it sign-extended
SUMFN, CMP, ERRLOOP, FLASH = 0x2037BF3C, 0x2037C0F8, 0x2037BFD4, 0x2037C468   # CMP = `cmp r0,r1` after `ldr r1,[sp,#8]`
HELPERS = (0x2034AE30, 0x203145E4)       # called after a successful check, before the NAND writer
READY = 0x2032FCA0                            # polled by the LED-blink wait loop 0x2037BC70 (device ready?)
JOB = 0x20347A00                               # job handler: lock, reset parser, then `bl 0x2037BFF4` (Fuse check)
JOB_HELPERS = (0x20319E6C, 0x20344AA0, 0x2037AE40, 0x2037B144)
RET = 0x1000   # unmapped sentinel return address


def run(image, stream, label, entry=ENTRY):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    uc.mem_map(BASE, RAM)
    uc.mem_write(BASE, image)
    log, st = [], {'i': 0, 'loops': 0, 'result': None}

    def ret(r0=0):
        uc.reg_write(UC_ARM_REG_R0, r0)
        uc.reg_write(UC_ARM_REG_PC, uc.reg_read(UC_ARM_REG_LR))

    def getchar(uc, a, s, u):
        if st['i'] >= len(stream):
            st['result'] = 'EOF while the handler still waits for stream data'
            uc.emu_stop()
            ret(-1)
            return
        c = stream[st['i']]
        st['i'] += 1
        ret(c - 256 if c > 127 else c)

    def puts(uc, a, s, u):
        p, b = uc.reg_read(UC_ARM_REG_R0), bytearray()
        while True:
            c = uc.mem_read(p + len(b), 1)[0]
            if not c: break
            b.append(c)
        log.append('console  %r' % bytes(b).decode('latin1'))
        ret(len(b))

    def skip(uc, a, s, u):
        log.append('stub    %#x() skipped' % a)
        ret()

    def ready(uc, a, s, u):
        st['ready'] = st.get('ready', 0) + 1
        if st['ready'] == 1:
            log.append('stub    %#x() polled by the wait/blink loop 0x2037BC70 -> 1 (device ready)' % a)
        ret(1)

    def cmp_hook(uc, a, s, u):
        log.append('compare additive_sum(payload)=%08X  header CheckSum=%08X  -> %s' % (
            uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R1),
            'EQUAL' if uc.reg_read(UC_ARM_REG_R0) == uc.reg_read(UC_ARM_REG_R1) else 'DIFFERENT'))

    def errloop(uc, a, s, u):
        st['loops'] += 1
        if st['loops'] == 1:
            log.append('halt    vendor error loop at %#x (dead loop `b %#x`)' % (a, a))
        if st['loops'] >= 3:
            st['result'] = 'REJECTED'
            uc.emu_stop()

    def flash(uc, a, s, u):
        args = [uc.reg_read(r) for r in (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3)]
        data = bytes(uc.mem_read(args[0], min(args[2], 48)))
        log.append('flash   NAND writer %#x called: src=%08X address=%08X length=%d (0x%X) flag=%d' % (a, args[0], args[1], args[2], args[2], args[3]))
        log.append('        first payload bytes in RAM buffer: %r' % data[:36])
        st['result'] = 'ACCEPTED -> flash writer'
        uc.emu_stop()

    def unmapped(uc, access, address, size, value, u):
        st['result'] = 'FAULT: unmapped access at %#x (pc %#x)' % (address, uc.reg_read(UC_ARM_REG_PC))
        uc.emu_stop()
        try:
            uc.mem_map(address & ~0xFFF, 0x1000)      # give the retry a page so emu_start returns cleanly
        except UcError:
            pass
        return True

    def returned(uc, a, s, u):
        st['result'] = 'RETURNED'
        uc.emu_stop()

    uc.hook_add(UC_HOOK_CODE, getchar, begin=GETSRC, end=GETSRC)
    uc.hook_add(UC_HOOK_CODE, puts, begin=PUTS, end=PUTS)
    uc.hook_add(UC_HOOK_CODE, skip, begin=LED, end=LED)
    for h in HELPERS + JOB_HELPERS:
        uc.hook_add(UC_HOOK_CODE, skip, begin=h, end=h)
    uc.hook_add(UC_HOOK_CODE, ready, begin=READY, end=READY)
    uc.hook_add(UC_HOOK_CODE, cmp_hook, begin=CMP, end=CMP)
    uc.hook_add(UC_HOOK_CODE, errloop, begin=ERRLOOP, end=ERRLOOP)
    uc.hook_add(UC_HOOK_CODE, flash, begin=FLASH, end=FLASH)
    uc.hook_add(UC_HOOK_MEM_FETCH_UNMAPPED, unmapped)
    uc.hook_add(UC_HOOK_MEM_READ_UNMAPPED, unmapped)
    uc.hook_add(UC_HOOK_MEM_WRITE_UNMAPPED, unmapped)
    uc.hook_add(UC_HOOK_INTR, lambda uc, n, u: (log.append('irq %d' % n), uc.emu_stop()))
    uc.reg_write(UC_ARM_REG_SP, 0x21D17FF0)
    uc.reg_write(UC_ARM_REG_LR, RET)
    uc.mem_map(RET & ~0xFFF, 0x1000)
    uc.hook_add(UC_HOOK_CODE, returned, begin=RET, end=RET)
    # module initialisation exactly as the handler does it when [0x21D00330]==0 (0x2037C02C..0x2037C03C):
    uc.reg_write(UC_ARM_REG_R0, 0x21D27000)   # receive buffer   (literal 0x2037CDB8)
    uc.reg_write(UC_ARM_REG_R1, 0x2180000)    # buffer size      (literal 0x2037CDB4)
    uc.reg_write(UC_ARM_REG_R2, GETCHAR)      # stream getchar   (sub r2,pc,#248 ror 30 = 0x3E0)
    uc.emu_start(0x2037BFD8, 0, count=6)       # ldr r3 ; mov ip ; str [r3] ; str [r3+4] ; str [r3+8] ; str [r3+0xc]
    print('== %s  (%d stream bytes)' % (label, len(stream)))
    pc = entry
    import os, collections
    hist = collections.deque(maxlen=int(os.environ.get('UC_TRACE', '0')))
    if hist is not None and os.environ.get('UC_TRACE'):
        uc.hook_add(UC_HOOK_CODE, lambda u, a, s2, u2: hist.append(a))
    for _ in range(400):                      # chunked run
        uc.emu_start(pc, 0, timeout=30 * 1000000)
        if st['result'] is not None:
            break
        pc = uc.reg_read(UC_ARM_REG_PC)
    shown = [l for l in log if not l.startswith('stub')]
    stubs = len(log) - len(shown)
    print('\n'.join('   ' + l for l in shown))
    if stubs:
        print('   (%d stubbed peripheral/LED calls omitted)' % stubs)
    print('   consumed %d stream bytes; RESULT: %s' % (st['i'], st['result'] or 'TIMEOUT/limit'))
    if os.environ.get('UC_TRACE'):
        print('   last PCs:', ' '.join('%x' % a for a in list(hist)[-40:]), ' now pc=%#x' % uc.reg_read(UC_ARM_REG_PC))
    return st['result']


def tiny(n=32):
    body = bytes((0x41 + (k * 7) % 26) for k in range(n))          # arbitrary attacker bytes
    hdr = b'FuseMB4S 00100000,%08X,' % n
    hdr += b'%08X,' % (sum(body) & 0xFFFFFFFF)
    return hdr + body


if __name__ == '__main__':
    image = open(sys.argv[1], 'rb').read()
    assert image[:4] == bytes.fromhex('18f09fe5'), 'not the decoded flat image'
    res = {}
    if '--job' in sys.argv:
        # start one level up: the print-job handler that registers the Fuse check for networked boards
        bad = bytearray(tiny()); bad[27:35] = b'0000099C'
        res['job handler + bad sum'] = run(image, bytes(bad), 'vendor print-job handler 0x20347A00 fed a bad-sum 32-byte stream', entry=JOB)
    if '--tiny' in sys.argv:
        res['tiny arbitrary payload'] = run(image, tiny(), 'attacker image with no valid firmware at all (32 arbitrary bytes)')
    for p in sys.argv[2:]:
        if p.startswith('--'):
            continue
        res[p.split('/')[-1]] = run(image, open(p, 'rb').read(), p.split('/')[-1])
    print('SUMMARY: ' + '; '.join('%s => %s' % kv for kv in res.items()))
