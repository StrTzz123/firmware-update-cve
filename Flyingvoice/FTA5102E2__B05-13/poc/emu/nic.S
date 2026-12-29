# MIPS o32, Linux 4.19. Invoke finit_module on the supplied matching Malta NIC module.
.set noreorder
.text
.globl _start
_start:
    lw $4, 8($sp)
    li $5, 0
    li $6, 0
    li $2, 4005
    syscall
    bnez $7, done
    nop
    move $4, $2
    la $5, empty
    li $6, 0
    li $2, 4348
    syscall
    bnez $7, done
    nop
    move $2, $0
done:
    move $4, $2
    li $2, 4001
    syscall
.data
empty: .byte 0
