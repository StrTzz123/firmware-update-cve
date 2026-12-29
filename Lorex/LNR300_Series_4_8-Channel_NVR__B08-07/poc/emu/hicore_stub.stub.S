; assembled at main=0xe6628
push {r4, r5, r6, r7, r8, r9, lr}
sub sp, sp, #4
mov r9, r1
ldr r8, [r9, #4]
ldr r6, [r9, #8]
mov r0, r8
mov r1, #0
bl #55104
mov r4, r0
mov r0, #0xE00000
bl #54288
mov r5, r0
mov r7, #0
mov r10, r5
rd_loop:
mov r0, r4
mov r1, r10
mov r2, #0x100000
bl #53520
cmp r0, #0
ble rd_done
add r10, r10, r0
add r7, r7, r0
b rd_loop
rd_done:
mov r0, r4
bl #55500
movw r0, #26920
movt r0, #14
mov r1, r8
mov r2, r7
ldr r3, [r5]
bl #52056
mov r0, #0
bl #53592
movw r0, #37052
movt r0, #252
mov r1, #1
str r1, [r0, #0x10]
mov r1, #0x10
str r1, [r0, #0x14]
mvn r1, #0
str r1, [r0, #24]
str r1, [r0, #28]
str r1, [r0, #32]
str r1, [r0, #36]
str r1, [r0, #40]
movw r0, #26975
movt r0, #14
movw r1, #1
movt r1, #0
movw r2, #16
movt r2, #0
movw r3, #65535
movt r3, #65535
bl #52056
mov r0, #0
bl #53592
mov r0, r5
mov r1, #0x434
mov r2, #0x434
bl #1016752
mov r4, r0
movw r0, #27062
movt r0, #14
mov r1, r4
bl #52056
mov r0, #0
bl #53592
ldr ip, [r5]
str ip, [sp, #-8]!
mov ip, #0
str ip, [sp, #4]
movw r0, #27117
movt r0, #14
mov r1, sp
ldr r2, [r5, #4]
ldr r3, [r5, #8]
bl #52056
mov r0, #0
bl #53592
add sp, sp, #8
movw r0, #27191
movt r0, #14
ldr r1, [r5, #0xc]
ldr r2, [r5, #0x10]
ldr r3, [r5, #0x14]
bl #52056
mov r0, #0
bl #53592
add r8, r5, #0x31
movw r0, #27242
movt r0, #14
ldr r1, [r5, #0x18]
mov r2, r8
bl #52056
mov r0, #0
bl #53592
cmp r4, #0
bne exit
cmp r6, #0
beq exit
mov r7, #0
cmp r6, #0
beq idx_done
idx_loop:
ldrb r0, [r6]
cmp r0, #0
beq idx_done
sub r0, r0, #0x30
mov r1, #10
mul r1, r1, r7
add r7, r1, r0
add r6, r6, #1
b idx_loop
idx_done:
add r4, r5, #0x40
mov r3, #0
mov r8, #0x434
off_loop:
cmp r3, r7
bge off_done
ldr r0, [r4, #0x24]
add r8, r8, r0
add r4, r4, #0x2c
add r3, r3, #1
b off_loop
off_done:
movw r0, #27277
movt r0, #14
mov r1, r7
mov r2, r4
mov r3, r8
bl #52056
mov r0, #0
bl #53592
movw r0, #27309
movt r0, #14
ldr r1, [r4, #0x24]
ldr r2, [r4, #0x28]
bl #52056
mov r0, #0
bl #53592
movw r0, #27343
movt r0, #14
bl #52056
mov r0, #0
bl #53592
add r0, r5, #0x40
mov r1, r7
add r2, r5, r8
mov r3, #0
sub sp, sp, #8
str r7, [sp]
mov ip, #0
str ip, [sp, #4]
bl #1008464
add sp, sp, #8
mov r4, r0
movw r0, #27419
movt r0, #14
mov r1, r4
bl #52056
mov r0, #0
bl #53592
exit:
mov r0, r4
bl #51996
