/* Minimal MIPS o32 entry (mirrors the vendor crt1 _start of firmware_upgrade.cgi) */
    .set noreorder
    .globl _start
    .type _start, @function
    .ent _start
_start:
    move  $fp, $zero
    bal   1f
    nop
1:  lui   $gp, %hi(_gp)
    addiu $gp, $gp, %lo(_gp)
    move  $ra, $zero
    la    $a0, helper_main
    lw    $a1, 0($sp)
    addiu $a2, $sp, 4
    addiu $at, $zero, -8
    and   $sp, $sp, $at
    addiu $sp, $sp, -0x20
    move  $a3, $zero
    sw    $zero, 0x10($sp)
    sw    $zero, 0x14($sp)
    sw    $sp, 0x18($sp)
    lw    $t9, %call16(__uClibc_main)($gp)
    jalr  $t9
    nop
2:  b     2b
    nop
    .end _start
