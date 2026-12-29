#!/usr/bin/env python3
"""Thread-pointer shim for running the Siklu (Cavium Octeon) glibc-2.4 userland under qemu-user.

The firmware's userland never loads the TLS thread pointer itself: it keeps it in GPR $26
($k0) and relies on the vendor kernel to install it there when returning to user space
after the `set_thread_area` syscall.  qemu-user only stores the value in the CP0
UserLocal register (readable with `rdhwr $rt, $29`), so every dynamically linked binary
of this rootfs crashes during TLS initialisation under qemu-mips64
(-> set_tid_address(0xffffffffffff89e0), SIGSEGV).

This script patches a *scratch copy* of lib64/ld-2.4.so (never the firmware image):
right after each `li $v0,5242 (set_thread_area); syscall` it inserts one instruction
`rdhwr $26, $29` (UserLocal -> $26).  The three sites have the forms

    syscall ; bnez $a3, <err> ; <delay slot>            (site at 0x4890)
    syscall ; beqz  $a3, <ok> ; <delay slot> ; <err...> (sites at 0x3498 and 0x71b0)

For the first form the not-taken error branch is replaced in place.  For the second
form the success branch is replaced by the rdhwr and the first two instructions of the
(error) fall-through path are replaced by `b <ok>` / `nop`.  On the success path the
executed instruction sequence is unchanged except for the added rdhwr; the
set_thread_area error path (never taken here) is dropped.

usage: tp_shim.py <scratch>/lib64/ld-2.4.so
"""
import struct
import sys

RDHWR_K0_ULR = 0x7C1AE83B            # rdhwr $26, $29
LI_V0_SET_THREAD_AREA = 0x2402147A   # addiu $v0, $zero, 5242  (n64 set_thread_area)
SYSCALL = 0x0000000C
NOP = 0x00000000


def main():
    path = sys.argv[1]
    data = bytearray(open(path, "rb").read())
    n = 0
    for i in range(0, len(data) - 24, 4):
        w0, w1, w2 = struct.unpack(">III", data[i:i + 12])
        if w0 != LI_V0_SET_THREAD_AREA or w1 != SYSCALL:
            continue
        op, rs, rt, imm = w2 >> 26, (w2 >> 21) & 31, (w2 >> 16) & 31, w2 & 0xFFFF
        if op == 5 and rs == 7 and rt == 0:          # bnez $a3, err
            data[i + 8:i + 12] = struct.pack(">I", RDHWR_K0_ULR)
            print("%#08x: %08x bnez $a3,%#x  -> %08x rdhwr $26,$29" % (i + 8, w2, (i + 12 + (imm << 2)) & 0xFFFFFFFFFFFF, RDHWR_K0_ULR))
            n += 1
        elif op == 4 and rs == 7 and rt == 0:        # beqz $a3, ok
            ok = i + 12 + (imm << 2)
            data[i + 8:i + 12] = struct.pack(">I", RDHWR_K0_ULR)
            data[i + 16:i + 20] = struct.pack(">I", 0x10000000 | (((ok - (i + 20)) >> 2) & 0xFFFF))  # b ok
            data[i + 20:i + 24] = struct.pack(">I", NOP)
            print("%#08x: %08x beqz $a3,%#x -> rdhwr $26,$29 ; (delay slot kept) ; %#x: b %#x ; nop"
                  % (i + 8, w2, ok, i + 16, ok))
            n += 1
    if n:
        open(path, "wb").write(data)
    print("patched %d set_thread_area site(s) in %s" % (n, path))


if __name__ == "__main__":
    main()
