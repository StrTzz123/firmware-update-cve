#!/usr/bin/env python3
"""B08-07 Level-2 harness builder: scratch copy of the vendor `hicore` whose `main()` is replaced by a
small ARM stub.  The stub loads an image, calls the UNMODIFIED vendor functions
  checkFirmware                  @ 0xF83B0   (XOR decode + additive header checksum + magic + model fields + "Lorex")
  sys_upg_write_flash_one_file   @ 0xF6350   (per-file additive checksum, then write)
with the vendor uClibc, and prints their return values.

Usage: make_harness.py <rootfs hicore> <output copy>
Only bytes inside main() change (stub + format strings).  Everything else is byte-identical.
"""
import struct, sys
from pathlib import Path
from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM

CHECK_FIRMWARE = 0xF83B0
WRITE_ONE_FILE = 0xF6350
DEV_TABLE = 0xFC90BC
PLT = dict(open=0xD740, read=0xD110, close=0xD8CC, malloc=0xD410, printf=0xCB58, exit=0xCB1C, fflush=0xD158)

FMT = [
    b'[stub] image %s: %d bytes read, raw first word 0x%08x\n\0',                       # 0
    b'[stub] device table @0xfc90bc set by stub: language=%d device_class=0x%x oemCode=0x%x\n\0',   # 1
    b'[vendor] checkFirmware(buf, 0x434, 0x434) returned %d\n\0',                        # 2
    b'[vendor] decoded header: magic=%s header_check_sum=0x%x header_length=%u\n\0',     # 3
    b'[vendor]   files=%u language=%u device_class=0x%x\n\0',                            # 4
    b'[vendor]   oemCode=0x%x devDes=%s\n\0',                                            # 5
    b'[stub] file[%d] "%s" at buf+%u\n\0',                                               # 6
    b'[stub]   size=%u stored_sum=0x%x\n\0',                                             # 7
    b'[stub] calling sys_upg_write_flash_one_file(table, idx, data, mode=0, idx)\n\0',   # 8
    b'[vendor] sys_upg_write_flash_one_file() returned %d\n\0',                          # 9
]
STR_OFF = 0x300          # format strings live at main+0x300
NEED = STR_OFF + sum(len(f) for f in FMT)


def find_main(data):
    entry = struct.unpack_from('<I', data, 0x18)[0]
    off = entry - 0x8000
    for i in range(0, 0x40, 4):            # _start: ldr r0,[pc,#imm] (main) ... b __uClibc_main
        w = struct.unpack_from('<I', data, off + i)[0]
        if w & 0xFFFFF000 == 0xE59F0000:
            return entry, struct.unpack_from('<I', data, off + i + 8 + (w & 0xFFF))[0]
    raise SystemExit('main literal not found')


def main_size(data, main):
    off = main - 0x8000
    i = off
    while i < off + 0x4000:
        if struct.unpack_from('<I', data, i)[0] in (0xE8BD8FF0, 0xE8BD8070, 0xE8BD87F0) and i > off + 0x40:
            return i - off
        i += 4
    return 0


def stub(main):
    s = []
    a = s.append

    def faddr(i):
        return main + STR_OFF + sum(len(f) for f in FMT[:i])

    def load(reg, value):
        a('movw %s, #%d' % (reg, value & 0xFFFF))
        a('movt %s, #%d' % (reg, value >> 16))

    def prints(i, *args):
        """printf(FMT[i], args...): args = list of (reg, 'reg'|'mem_reg_offset') ; at most 3 varargs."""
        load('r0', faddr(i))
        for n, (reg, src) in enumerate(args):
            if src == 'reg':
                a('mov r%d, %s' % (n + 1, reg))
            elif src == 'imm':                             # reg holds a Python int
                load('r%d' % (n + 1), reg)
            elif src == 'sp':
                a('mov r%d, sp' % (n + 1))
            else:
                a('ldr r%d, [%s]' % (n + 1, src))
        a('bl #%d' % PLT['printf'])
        a('mov r0, #0')
        a('bl #%d' % PLT['fflush'])        # unbuffered evidence: flush after every line

    a('push {r4, r5, r6, r7, r8, r9, lr}')
    a('sub sp, sp, #4')                    # 8-byte align the stack for the AAPCS calls
    a('mov r9, r1')                        # argv
    a('ldr r8, [r9, #4]')                  # argv[1] = image path
    a('ldr r6, [r9, #8]')                  # argv[2] = table index (optional)
    a('mov r0, r8')
    a('mov r1, #0')
    a('bl #%d' % PLT['open'])
    a('mov r4, r0')                        # fd
    a('mov r0, #0xE00000')                 # 14 MiB
    a('bl #%d' % PLT['malloc'])
    a('mov r5, r0')                        # buf
    a('mov r7, #0')                        # total
    a('mov r10, r5')                       # p (r10 is callee-saved; r0-r3, ip are not)
    a('rd_loop:')
    a('mov r0, r4')
    a('mov r1, r10')
    a('mov r2, #0x100000')
    a('bl #%d' % PLT['read'])
    a('cmp r0, #0')
    a('ble rd_done')
    a('add r10, r10, r0')
    a('add r7, r7, r0')
    a('b rd_loop')
    a('rd_done:')
    a('mov r0, r4')
    a('bl #%d' % PLT['close'])
    prints(0, ('r8', 'reg'), ('r7', 'reg'), ('r5', 'r5'))
    # device capability table stand-in (normally filled by hicore init from the running device)
    load('r0', DEV_TABLE)
    a('mov r1, #1')
    a('str r1, [r0, #0x10]')               # language = 1
    a('mov r1, #0x10')
    a('str r1, [r0, #0x14]')               # device_class = 0x10
    a('mvn r1, #0')
    for o in (0x18, 0x1C, 0x20, 0x24, 0x28):
        a('str r1, [r0, #%d]' % o)         # oemCode / version / res_feature bytes = 0xff (wildcard)
    prints(1, (1, 'imm'), (0x10, 'imm'), (0xFFFFFFFF, 'imm'))
    # vendor checkFirmware(buf, 0x434, 0x434)
    a('mov r0, r5')
    a('mov r1, #0x434')
    a('mov r2, #0x434')
    a('bl #%d' % CHECK_FIRMWARE)
    a('mov r4, r0')                        # ret
    prints(2, ('r4', 'reg'))
    # decoded header (checkFirmware decodes in place, also on the failure paths)
    a('ldr ip, [r5]')                      # magic: 4 bytes + NUL terminator on the stack
    a('str ip, [sp, #-8]!')
    a('mov ip, #0')
    a('str ip, [sp, #4]')
    prints(3, ('', 'sp'), ('', 'r5, #4'), ('', 'r5, #8'))
    a('add sp, sp, #8')
    prints(4, ('', 'r5, #0xc'), ('', 'r5, #0x10'), ('', 'r5, #0x14'))
    a('add r8, r5, #0x31')
    prints(5, ('', 'r5, #0x18'), ('r8', 'reg'))
    a('cmp r4, #0')
    a('bne exit')                          # header rejected -> stop here
    a('cmp r6, #0')
    a('beq exit')                          # no table index given -> header check only
    # parse decimal index from argv[2]
    a('mov r7, #0')
    a('cmp r6, #0')
    a('beq idx_done')
    a('idx_loop:')
    a('ldrb r0, [r6]')
    a('cmp r0, #0')
    a('beq idx_done')
    a('sub r0, r0, #0x30')
    a('mov r1, #10')
    a('mul r1, r1, r7')
    a('add r7, r1, r0')
    a('add r6, r6, #1')
    a('b idx_loop')
    a('idx_done:')
    # walk the decoded table: r4 = &desc[idx], r8 = file offset in the image
    a('add r4, r5, #0x40')
    a('mov r3, #0')
    a('mov r8, #0x434')
    a('off_loop:')
    a('cmp r3, r7')
    a('bge off_done')
    a('ldr r0, [r4, #0x24]')             # desc->size
    a('add r8, r8, r0')
    a('add r4, r4, #0x2c')
    a('add r3, r3, #1')
    a('b off_loop')
    a('off_done:')
    prints(6, ('r7', 'reg'), ('r4', 'reg'), ('r8', 'reg'))
    prints(7, ('', 'r4, #0x24'), ('', 'r4, #0x28'))
    prints(8)
    # vendor sys_upg_write_flash_one_file(table, idx, data, 0, idx)
    a('add r0, r5, #0x40')
    a('mov r1, r7')
    a('add r2, r5, r8')
    a('mov r3, #0')
    a('sub sp, sp, #8')
    a('str r7, [sp]')
    a('mov ip, #0')
    a('str ip, [sp, #4]')
    a('bl #%d' % WRITE_ONE_FILE)
    a('add sp, sp, #8')
    a('mov r4, r0')
    prints(9, ('r4', 'reg'))
    a('exit:')
    a('mov r0, r4')
    a('bl #%d' % PLT['exit'])
    src = '\n'.join(s) + '\n'
    enc, _ = Ks(KS_ARCH_ARM, KS_MODE_ARM).asm(src, main)
    return bytes(enc), src


def main():
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    data = bytearray(src.read_bytes())
    entry, main_addr = find_main(data)
    size = main_size(data, main_addr)
    code, asm_src = stub(main_addr)
    print('entry=0x%x main=0x%x main_size>=0x%x stub=0x%x bytes, need 0x%x' % (entry, main_addr, size, len(code), NEED))
    assert len(code) <= STR_OFF, 'stub too long'
    assert size == 0 or size >= NEED, 'main() too small to host the stub'
    assert main_addr + NEED < 0x7E1B2C + 0x8000
    data[main_addr - 0x8000: main_addr - 0x8000 + len(code)] = code
    pos = main_addr + STR_OFF
    for f in FMT:
        data[pos - 0x8000: pos - 0x8000 + len(f)] = f
        pos += len(f)
    assert struct.unpack_from('<I', data, 0x18)[0] == entry          # e_entry untouched: libc _start still runs
    # the bytes replaced were the head of main(): save them for the evidence
    Path(str(dst) + '.main_original.bin').write_bytes(src.read_bytes()[main_addr - 0x8000: main_addr - 0x8000 + NEED])
    Path(str(dst) + '.stub.S').write_text('; assembled at main=0x%x\n' % main_addr + asm_src)
    dst.write_bytes(bytes(data))
    dst.chmod(0o755)
    print('wrote', dst)


if __name__ == '__main__':
    main()
