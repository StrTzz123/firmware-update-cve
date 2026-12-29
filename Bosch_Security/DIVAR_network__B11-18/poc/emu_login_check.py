#!/usr/bin/env python3
"""Function-level CPU emulation (Unicorn, ARM) of the vendor `upgraded` login handler - B11-18.

Why: in full-system QEMU the unmodified daemon aborts during its Hi3536 hardware initialisation
(/dev/dh_resource missing) before it binds TCP 3800, so the login handler cannot be reached over the
network inside the VM. Here the REAL machine code of /bin/busybox (applet `upgraded`) is executed instead:
the image is mapped at its link addresses (unmodified bytes, every instruction of the examined path is
the vendor's own code, including its strcmp) and the CPU is started at the credential check that
follows the packet parse:

  0x136394  r4 = packet ; if body length [r4+4] == 0: user = memcpy(sp+0x40, packet+8, 8),
            password = memcpy(sp+0x4c, packet+0x10, 8)            <- 32-byte login header form
  0x136400  strcmp(user, "dahua") ; strcmp(password, "dahua")
  0x136424  both equal -> 0x136cf8 -> 0x136794 "UPGRADED_MSG: Login success!" -> reply result 0
  0x136428  otherwise   -> lookup in /mnt/mtd/Config/passwd, /mnt/mtd/Config/Account1, /etc/passwd
            -> with no such file: "Account not exist!" -> reply result -1

Only external calls are intercepted and skipped (return address taken from lr): fopen() returns NULL
(a device without those config files), the log printer and the reply builder capture their arguments.

Usage: ~/.conda/envs/iotverify/bin/python -I emu_login_check.py <path to vendor /bin/busybox>
"""
import struct, sys
from unicorn import Uc, UC_ARCH_ARM, UC_MODE_ARM, UC_HOOK_CODE
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R2, UC_ARM_REG_R6, UC_ARM_REG_R7, UC_ARM_REG_R8,
                               UC_ARM_REG_R9, UC_ARM_REG_SP, UC_ARM_REG_LR)
from elftools.elf.elffile import ELFFile

STACK, STACK_SZ, PKT = 0x2000000, 0x100000, 0x3000000
G_CONN = 0x470808                 # upgraded connection struct ; +0xc = receive-buffer pointer
FOPEN, REPLY, START = 0x28d664, 0x135b14, 0x136394
LOGS = (0x28ee80, 0x28bb9c, 0x28bbd8)      # UPGRADED_MSG printer, UPGRADED_ERR(LINE) printer, snprintf-like
NOTE = {0x136428: 'not the hard-coded pair -> password-file lookup',
        0x136cf8: 'both strcmp() == 0 -> 0x136cf8 -> 0x136794',
        0x13647c: 'last fallback: system password file /etc/passwd'}


def cstr(uc, va, n=96):
    return bytes(uc.mem_read(va, n)).split(b'\0')[0].decode('latin1')


def load(path):
    uc = Uc(UC_ARCH_ARM, UC_MODE_ARM)
    with open(path, 'rb') as f:
        segs = [s for s in ELFFile(f).iter_segments() if s['p_type'] == 'PT_LOAD']
        lo = min(s['p_vaddr'] for s in segs) & ~0xfff
        hi = max(s['p_vaddr'] + s['p_memsz'] for s in segs)
        uc.mem_map(lo, (hi - lo + 0xfff) & ~0xfff)
        for s in segs:
            uc.mem_write(s['p_vaddr'], s.data())
    uc.mem_map(STACK, STACK_SZ)
    uc.mem_map(PKT, 0x2000)
    return uc


def login_pkt(user, password):
    """32-byte login header: [0]=cmd 0x10, [4:8]=body length 0, [8:16]=user, [16:24]=password."""
    return struct.pack('<BBBBI', 0x10, 0, 0, 0, 0) + user.ljust(8, b'\0') + password.ljust(8, b'\0') + b'\0' * 8


def run(uc, user, password):
    out, st = [], {'n': 0, 'next': START, 'done': None}
    sp = STACK + STACK_SZ - 0x800

    def hook(uc, addr, size, _):
        if addr == 0x136408:                                  # vendor strcmp(user, "dahua")
            out.append('    0x136408 strcmp(<%s>, "dahua") ...' % cstr(uc, sp + 0x40))
        elif addr == 0x13640c:
            out.append('    0x13640c   -> returns %d' % uc.reg_read(UC_ARM_REG_R0))
        elif addr == 0x13641c:
            out.append('    0x13641c strcmp(<%s>, "dahua") ...' % cstr(uc, sp + 0x4c))
        elif addr == 0x136420:
            out.append('    0x136420   -> returns %d' % uc.reg_read(UC_ARM_REG_R0))
        elif addr in NOTE:
            out.append('    0x%06x %s' % (addr, NOTE[addr]))
        elif addr == FOPEN:
            out.append('    0x%06x fopen("%s", "r") -> NULL (intercepted: file absent)' % (addr, cstr(uc, uc.reg_read(UC_ARM_REG_R0))))
            st['next'] = uc.reg_read(UC_ARM_REG_LR)
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.emu_stop()
        elif addr in LOGS:
            if addr != 0x28bbd8:
                out.append('    0x%06x log: %s' % (addr, cstr(uc, uc.reg_read(UC_ARM_REG_R0)).rstrip('\n')))
            st['next'] = uc.reg_read(UC_ARM_REG_LR)
            uc.reg_write(UC_ARM_REG_R0, 0)
            uc.emu_stop()
        elif addr == REPLY:
            st['done'] = (uc.reg_read(UC_ARM_REG_R0), uc.reg_read(UC_ARM_REG_R2))
            uc.emu_stop()

    uc.mem_write(PKT, login_pkt(user, password))
    uc.mem_write(G_CONN + 0xc, struct.pack('<I', PKT))       # conn->buf = packet
    uc.mem_write(G_CONN + 8, struct.pack('<I', 0))
    uc.reg_write(UC_ARM_REG_R6, 0)                          # r6 = 0, sb(r9) = 1 (as set by the handler prologue)
    uc.reg_write(UC_ARM_REG_R9, 1)
    uc.reg_write(UC_ARM_REG_R7, 0x10)                       # r7 = command byte of the packet (loaded at 0x1361c4)
    uc.reg_write(UC_ARM_REG_R8, G_CONN)
    uc.reg_write(UC_ARM_REG_SP, sp)
    uc.reg_write(UC_ARM_REG_LR, 0x4000000)                  # sentinel return address
    h = uc.hook_add(UC_HOOK_CODE, hook)
    try:
        while st['done'] is None:
            pc, st['next'] = st['next'], None
            try:
                uc.emu_start(pc, 0, count=2000000)
            except Exception as e:
                out.append('    stopped: %s' % e)
                break
            if st['next'] is None:
                break
    finally:
        uc.hook_del(h)
    return out, st['done']


def main():
    uc = load(sys.argv[1])
    print('Unicorn %s ARM: vendor /bin/busybox (applet upgraded) mapped unmodified, start at 0x136394' % __import__('unicorn').__version__)
    for u, p in ((b'dahua', b'dahua'), (b'dahua', b'wrongps1'), (b'root', b'wrongps1'), (b'admin', b'admin')):
        out, done = run(uc, u, p)
        print('[*] login packet: user=%r password=%r' % (u.decode(), p.decode()))
        print('\n'.join(out))
        if done:
            cmd, res = done
            print('    => reply builder called with cmd=0x%02x result=%d  ==> %s' % (
                cmd, res, 'LOGIN SUCCESS' if res == 0 else 'LOGIN REFUSED'))
        else:
            print('    => trace did not reach the reply builder')
        print()


if __name__ == '__main__':
    main()
