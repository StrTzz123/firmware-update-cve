@ ARM EABI: finit_module on stdin, no flags or arguments. Return errno on failure.
.syntax unified
.arm
.section .text
.global _start
_start:
 mov r0, #0
 adr r1, empty
 mov r2, #0
 movw r7, #379
 svc #0
 rsb r0, r0, #0
 mov r7, #1
 svc #0
empty:
 .asciz ""
