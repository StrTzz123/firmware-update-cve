/* Guest-only, read-only memory model. (address, buffer, byte count) */
.set noreorder
.set noat
.text
    lui $t0, 0xbf00
    subu $t1, $a0, $t0
    lui $t0, 0x0080
    sltu $t2, $t1, $t0
    beqz $t2, bad
    subu $t0, $t0, $t1
    sltu $t2, $t0, $a2
    bnez $t2, bad
    lui $t0, 0x8100
    beqz $a2, done
    addu $t0, $t0, $t1
more:
    lbu $t1, 0($t0)
    addiu $a2, $a2, -1
    sb $t1, 0($a1)
    addiu $t0, $t0, 1
    bnez $a2, more
    addiu $a1, $a1, 1
done:
    jr $ra
    move $v0, $zero
bad:
    jr $ra
    li $v0, -1
