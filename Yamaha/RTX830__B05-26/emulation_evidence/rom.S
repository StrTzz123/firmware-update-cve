/* Minimal diagnostic ROM for flash probing, loaded in RAM @0x14000.
 * Model one blank bank at 0xf8000000 with 512 64K sectors.
 * Not a vendor boot ROM. Unsupported methods return zero.
 */
.syntax unified
.cpu cortex-a9
.arm
.macro no_service slot
.org \slot
 mov r0,#0
 bx lr
.endm
no_service 0x0
no_service 0x100
no_service 0x200
.org 0x300
 mov r0,#0xf8000000
 bx lr
.org 0x400
 mov r0,#0
 bx lr
.org 0x500
 cmp r1,#512
 addlo r0,r0,r1,lsl #16
 movhs r0,#0
 bx lr
.org 0x600
 mov r0,#0x10000
 bx lr
no_service 0x700
no_service 0x800
no_service 0x900
no_service 0xa00
no_service 0xb00
no_service 0xc00
no_service 0xd00
no_service 0xe00
no_service 0xf00
