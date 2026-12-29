// Minimal ARM64 finit_module(2) helper to load the Debian guest modules before /init.
// argv[1] = uncompressed .ko. Return positive errno on failure.
.text
.global _start
_start:
    mov x0, #-100
    ldr x1, [sp,#16]
    mov x2, #0
    mov x3, #0
    mov x8, #56
    svc #0
    cmp x0,#0
    b.lt 1f
    adr x1, empty
    mov x2,#0
    mov x8,#273
    svc #0
1:  neg x0,x0
    mov x8,#93
    svc #0
empty:
    .byte 0
