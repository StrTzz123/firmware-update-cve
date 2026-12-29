
.text
.globl _start
_start:                           // entered right after the original prologue (0x20 bytes kept):
                                 // stack check done, 0x1a0-byte frame allocated, FP/LR saved at its top
    .rept   25                    // zero the locals [sp, sp+0x190): never show stale words to the GC
    stp     xzr, xzr, [sp], #16
    .endr
    str     xzr, [sp]
    sub     sp, sp, #0x190

    adr     x0, path              // data, err := os.ReadFile(PATH)
    mov     x1, #PLEN
    .word   0xdead0002            // bl    os.ReadFile                   (patched)
    cbnz    x3, readerr

    mov     x3, xzr               // err = fs.checkBinary(data, nil)     (nil logger = no log output)
    mov     x4, xzr
    .word   0xdead0003            // bl    fs.checkBinary                (patched)
    cbz     x3, accepted          // returns ([]byte, error): error interface is (x3 itab, x4 data)
    mov     x19, x3               // msg := err.Error()   (itab.fun[0], receiver in x0)
    mov     x0, x4
    ldr     x1, [x19, #24]
    blr     x1
    mov     x21, x0
    mov     x20, x1
    adr     x1, m_prefix
    mov     x2, #16
    bl      put
    bl      put_path
    adr     x1, m_eq
    mov     x2, #5
    bl      put
    mov     x1, x21
    mov     x2, x20
    bl      put
    adr     x1, m_nl
    mov     x2, #1
    bl      put
    mov     x0, #1
    b       finish

accepted:
    adr     x1, m_prefix
    mov     x2, #16
    bl      put
    bl      put_path
    adr     x1, m_eqnil
    mov     x2, #10
    bl      put
    mov     x0, #0
    b       finish

readerr:
    adr     x1, m_readerr
    mov     x2, #MREADERR_LEN
    bl      put
    mov     x0, #2

finish:
    mov     x8, #94               // exit_group(code)
    svc     #0

put:                              // write(1, x1, x2)   -- clobbers x0/x1/x2/x8 only
    mov     x0, #1
    mov     x8, #64
    svc     #0
    ret
put_path:
    adr     x1, path
    mov     x2, #PLEN
    b       put

path:
    .asciz "/qtech/qprobe"
    .equ    PLEN, . - path - 1
m_prefix:  .ascii "fs.checkBinary(\""
m_eq:      .ascii ") = "
m_eqnil:   .ascii ") = <nil>\n"
m_nl:      .ascii "\n"
m_readerr: .ascii "os.ReadFile failed (error interface != nil)\n"
    .equ    MREADERR_LEN, . - m_readerr
