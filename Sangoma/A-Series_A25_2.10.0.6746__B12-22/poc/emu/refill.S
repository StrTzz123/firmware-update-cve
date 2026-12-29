/* Diagnostic Malta boot ROM. No firmware code or firmware data modified.
 * Map the otherwise absent ff400000/8K peripheral window onto two RAM pages.
 * Stop for unrelated exceptions. k0, k1 reserved by ABI for kernel/exception use.
 */
.set noreorder
.set noat
.text
.org 0x200
    mfc0 $k0, $8
    nop
    srl $k0, $k0, 13
    li $k1, (0xff400000 >> 13)
    bne $k1, $k0, halt
    nop
    lui $k0, 0xff40
    mtc0 $k0, $10
    mtc0 $zero, $5
    li $k0, ((0x01ffc000 >> 6) | 0x17)
    mtc0 $k0, $2
    li $k0, ((0x01ffd000 >> 6) | 0x17)
    mtc0 $k0, $3
    mtc0 $zero, $0
    nop
    nop
    tlbwi
    nop
    nop
#ifdef MASK_MALTA_PIC
    lui $k0, 0xb000
    li $k1, 0xff
    sb $k1, 0x21($k0)
    sb $k1, 0xa1($k0)
    sync
#endif
#include "window.inc"
    eret
    nop
halt:
    b halt
    nop
.org 0x380
trap:
    b trap
    nop
