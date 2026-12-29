#!/usr/bin/env python3
"""Build a qemu-user harness from the vendor ISS.exe (cnMatrix EX 5.0.3-r4, B11-07).

The vendor CLI handler `cli_cust_boot_allow_dev_key` (0x01b2f548) is called from the CLI
dispatcher only; its I/O helpers need a live CLI session (CliReadPassword -> CliGetContext).
To execute the *unmodified* handler machine code under qemu-arm with the vendor's real
libc (strcmp/unlink/symlink/memset via the real PLT/ld.so), a scratch copy is made in
which only the I/O plumbing is redirected:

  1. ELF e_entry            -> stub_entry  (calls the handler with r1 = argv[1]-'0')
  2. literal [0x01b2f65c]   : CliPrintf  -> stub_print  (write(1, fmt, strlen))
  3. literal [0x01b2f66c]   : CliFlush  -> stub_flush  (bx lr)
  4. body of CliReadPassword (0x0089d638, 604 B) overwritten with the stubs; the handler's
     literal [0x01b2f654] still points to 0x0089d638, now stub_read_password
     (write(1, prompt); read(0, buf, size-1)).

The handler body itself (0x01b2f548-0x01b2f648), its strcmp("go-cnMatrix") branch, the
unlink("/etc/image.crt") and the two symlink() calls are NOT modified.

usage: make_harness.py <original ISS.exe> <patched ISS.exe> [--diff-map out.txt]
"""
import struct
import sys

from keystone import Ks, KS_ARCH_ARM, KS_MODE_ARM, KS_MODE_LITTLE_ENDIAN

HANDLER = 0x01B2F548
CLI_READ_PASSWORD = 0x0089D638          # 604 bytes, replaced by the stubs
CLI_READ_PASSWORD_LEN = 604
LIT_CLIREAD = 0x01B2F654                # handler literal: CliReadPassword
LIT_CLIPRINTF = 0x01B2F65C              # handler literal: CliPrintf
LIT_CLIFLUSH = 0x01B2F66C               # handler literal: CliFlush

STUBS = r"""
    // ---- stub_read_password(const char *prompt, char *buf, int size) -> 0 ----
    push  {r4, r5, lr}
    mov   r4, r1
    mov   r5, r2
    mov   r2, #0
sr_len:
    ldrb  r3, [r0, r2]
    cmp   r3, #0
    beq   sr_prompt
    add   r2, r2, #1
    b     sr_len
sr_prompt:
    mov   r1, r0
    mov   r0, #1
    mov   r7, #4            // write(1, prompt, len)
    svc   #0
    mov   r0, #0
    mov   r1, r4
    sub   r2, r5, #1
    mov   r7, #3            // read(0, buf, size-1)
    svc   #0
    cmp   r0, #0
    movlt r0, #0
    strb  r0, [r4, r0]      // NUL terminate
sr_strip:
    sub   r2, r0, #1
    cmp   r2, #0
    blt   sr_done
    ldrb  r3, [r4, r2]
    cmp   r3, #10           // '\n'
    beq   sr_cut
    cmp   r3, #13           // '\r'
    bne   sr_done
sr_cut:
    mov   r3, #0
    strb  r3, [r4, r2]
    sub   r0, r0, #1
    b     sr_strip
sr_done:
    mov   r0, #0
    pop   {r4, r5, lr}
    bx    lr

    // ---- stub_print(session, const char *fmt, ...) ----
    push  {lr}
    mov   r0, r1
    mov   r2, #0
sp_len:
    ldrb  r3, [r0, r2]
    cmp   r3, #0
    beq   sp_out
    add   r2, r2, #1
    b     sp_len
sp_out:
    mov   r1, r0
    mov   r0, #1
    mov   r7, #4            // write(1, fmt, len)
    svc   #0
    mov   r0, #0
    pop   {pc}

    // ---- stub_flush(session) ----
    bx    lr
"""

ENTRY = r"""
    // ---- stub_entry: ELF entry point ----
    // [sp]=argc, [sp+4]=argv[0], [sp+8]=argv[1]
    ldr   r3, [sp, #8]
    mov   r1, #0
    cmp   r3, #0
    ldrbne r1, [r3]
    sub   r1, r1, #48       // '1' -> 1 (boot allow_dev_key), '0'/absent -> 0 (no boot allow_dev_key)
    mov   r0, #0            // session handle
    ldr   r3, se_ptr
    blx   r3                // cli_cust_boot_allow_dev_key(session, flag)
    mov   r1, r0
    mov   r0, #1
    mov   r7, #1            // exit(handler return value)
    svc   #0
se_ptr:
    .word 0x01b2f548
"""


def asm(src, addr):
    ks = Ks(KS_ARCH_ARM, KS_MODE_ARM + KS_MODE_LITTLE_ENDIAN)
    enc, _ = ks.asm(src, addr)
    return bytes(enc)


def main():
    src, dst = sys.argv[1], sys.argv[2]
    log = []
    d = bytearray(open(src, "rb").read())
    base = 0x10000                      # first PT_LOAD: file offset = vaddr - 0x10000

    def off(v):
        return v - base

    def patch(vaddr, new, why):
        o = off(vaddr)
        old = bytes(d[o:o + len(new)])
        d[o:o + len(new)] = new
        log.append("0x%08x: %-24s -> %-24s  %s" % (vaddr, old.hex(), new.hex(), why))

    # 1) stubs over the body of CliReadPassword
    a = CLI_READ_PASSWORD
    # each stub is assembled separately so that its address is known exactly
    p_read = asm(STUBS.split("    // ---- stub_print")[0], a)
    stub_print = a + len(p_read)
    p_print = asm("    // ---- stub_print" + STUBS.split("    // ---- stub_print")[1].split("    // ---- stub_flush")[0], stub_print)
    stub_flush = stub_print + len(p_print)
    p_flush = asm("    bx lr\n", stub_flush)
    stub_entry = stub_flush + len(p_flush)
    p_entry = asm(ENTRY, stub_entry)
    code = p_read + p_print + p_flush + p_entry
    assert stub_entry + len(p_entry) <= CLI_READ_PASSWORD + CLI_READ_PASSWORD_LEN, "stubs too large"
    patch(a, code, "I/O stubs replace body of CliReadPassword")
    # 2) ELF entry (file offset 0x18 = ELF32 e_entry, outside the vaddr mapping)
    assert struct.unpack_from("<I", d, 0x18)[0] == 0x005054DC, "unexpected original e_entry"
    old = bytes(d[0x18:0x1C])
    d[0x18:0x1C] = struct.pack("<I", stub_entry)
    log.append("file 0x00000018: %-20s -> %-20s  ELF header e_entry 0x005054dc -> stub_entry 0x%08x"
               % (old.hex(), struct.pack("<I", stub_entry).hex(), stub_entry))
    # 3) + 4) literal pool of the handler
    assert struct.unpack_from("<I", d, off(LIT_CLIPRINTF))[0] == 0x008D9E8C, "unexpected literal (CliPrintf)"
    assert struct.unpack_from("<I", d, off(LIT_CLIFLUSH))[0] == 0x008DAC80, "unexpected literal (CliFlush)"
    assert struct.unpack_from("<I", d, off(LIT_CLIREAD))[0] == CLI_READ_PASSWORD, "unexpected literal (CliReadPassword)"
    patch(LIT_CLIPRINTF, struct.pack("<I", stub_print), "handler literal CliPrintf 0x008d9e8c -> stub_print 0x%08x" % stub_print)
    patch(LIT_CLIFLUSH, struct.pack("<I", stub_flush), "handler literal CliFlush 0x008dac80 -> stub_flush 0x%08x" % stub_flush)
    open(dst, "wb").write(d)
    print("source %s\noutput %s" % (src, dst))
    for l in log:
        print("  " + l)
    print("  stub addresses: read_password=0x%08x print=0x%08x flush=0x%08x entry=0x%08x (end 0x%08x)"
          % (a, stub_print, stub_flush, stub_entry, stub_entry + len(p_entry)))
    print("  handler body 0x%08x-0x%08x untouched: %s" % (HANDLER, HANDLER + 0x100,
          bytes(d[off(HANDLER):off(HANDLER) + 0x100]) == bytes(open(src, "rb").read()[off(HANDLER):off(HANDLER) + 0x100])))


if __name__ == "__main__":
    main()
