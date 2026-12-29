    .set noreorder
    .option pic0
    .section .text
    .globl _start
    .type _start,@function
    .ent _start
_start:
    lui   $gp, 0x1b0
    addiu $gp, $gp, 0xc80
    move  $s0, $sp
    lw    $s1, 0($s0)            # argc
    lw    $s2, 8($s0)            # argv[1] = image path
    lw    $s7, 12($s0)           # argv[2] = mode: b | h | f
    li    $t0, -16
    addiu $sp, $sp, -0x8000
    and   $sp, $sp, $t0

    la    $a0, banner
    jal   print_str
    nop
    la    $a0, msg_note
    jal   print_str
    nop
    la    $a0, msg_argc
    jal   print_kv
    move  $a1, $s1
    la    $a0, msg_argv1
    jal   print_kv
    move  $a1, $s2

    beqz  $s2, fail
    nop
    move  $a0, $s2
    move  $a1, $zero
    move  $a2, $zero
    li    $v0, 4005              # open
    syscall
    bnez  $a3, fail
    move  $s6, $v0
    move  $s3, $v0
    move  $a0, $zero
    li    $a1, 0x2000000
    li    $a2, 3
    li    $a3, 0x802             # MAP_PRIVATE|MAP_ANONYMOUS (MIPS)
    li    $t0, -1
    sw    $t0, 16($sp)
    sw    $zero, 20($sp)
    li    $v0, 4210              # mmap2
    syscall
    bnez  $a3, fail
    move  $s6, $v0
    move  $s4, $v0
    move  $s5, $zero
read_loop:
    move  $a0, $s3
    addu  $a1, $s4, $s5
    li    $a2, 0x100000
    li    $v0, 4003              # read
    syscall
    bnez  $a3, fail
    move  $s6, $v0
    move  $t0, $v0
    beqz  $t0, read_done
    nop
    li    $t1, 0x100000
    sltu  $t1, $t0, $t1
    bnez  $t1, read_done
    addu  $s5, $s5, $t0
    b     read_loop
    nop
read_done:
    move  $a0, $s3
    li    $v0, 4006              # close
    syscall

    la    $a0, msg_size
    jal   print_kv
    move  $a1, $s5
    # mode u = call FirmwareDownload::upx_unpack() on a zeroed FirmwareDownload object
    beqz  $s7, not_u
    nop
    lbu   $t0, 0($s7)
    li    $t1, 0x75              # 'u'
    bne   $t0, $t1, not_u
    nop
    addiu $sp, $sp, -0x2000
    move  $t8, $sp
    li    $t9, 0x800
1:  sw    $zero, 0($t8)
    addiu $t8, $t8, 4
    addiu $t9, $t9, -1
    bnez  $t9, 1b
    nop
    sw    $s4, 0($sp)            # FirmwareDownload::data
    sw    $s5, 8($sp)            # FirmwareDownload::size
    la    $a0, msg_upx
    jal   print_str
    nop
    move  $a0, $sp
    li    $t9, 0x73a418          # FirmwareDownload::upx_unpack
    jalr  $t9
    nop
    move  $s6, $v0
    la    $a0, msg_rc
    jal   print_kv
    move  $a1, $s6
    b     done
    nop
not_u:
    # mode b = skip hdrcheck
    beqz  $s7, do_hdr
    nop
    lbu   $t0, 0($s7)
    li    $t1, 0x62              # 'b'
    beq   $t0, $t1, skip_hdr
    nop
do_hdr:
    la    $a0, msg_hdrcheck
    jal   print_str
    nop
    move  $a0, $s4
    addiu $a1, $sp, 0x100
    li    $t9, 0x74a980          # mscc_vimage_hdrcheck
    jalr  $t9
    nop
    move  $s6, $v0
    la    $a0, msg_rc
    jal   print_kv
    move  $a1, $s6
    lw    $a0, 0x100($sp)
    beqz  $a0, 1f
    nop
    jal   print_str
    nop
    li    $a0, 10
    jal   print_char
    nop
1:
skip_hdr:
    la    $a0, msg_findtlv
    jal   print_str
    nop
    move  $a0, $s4
    addiu $a1, $sp, 0x110
    li    $a2, 1
    li    $t9, 0x74a470          # mscc_vimage_find_tlv
    jalr  $t9
    nop
    move  $s6, $v0
    la    $a0, msg_sigoff
    subu  $a1, $s6, $s4
    jal   print_kv
    nop
    la    $a0, msg_siglen
    lw    $a1, 0x118($sp)
    jal   print_kv
    nop
    beqz  $s6, 2f
    nop
    la    $a0, msg_validate
    jal   print_str
    nop
    move  $a0, $s4
    move  $a1, $s6
    lw    $a2, 0x118($sp)
    li    $t9, 0x74afa0          # mscc_vimage_validate
    jalr  $t9
    nop
    move  $s6, $v0
    la    $a0, msg_rc
    jal   print_kv
    move  $a1, $s6
2:
    beqz  $s7, done
    nop
    lbu   $t0, 0($s7)
    li    $t1, 0x66              # 'f'
    bne   $t0, $t1, done
    nop
    la    $a0, msg_fwcheck
    jal   print_str
    nop
    move  $a0, $s4
    move  $a1, $s5
    li    $t9, 0x746480          # firmware_check
    jalr  $t9
    nop
    move  $s6, $v0
    la    $a0, msg_rc
    jal   print_kv
    move  $a1, $s6
done:
    li    $a0, 0
    li    $v0, 4246              # exit_group
    syscall
fail:
    la    $a0, msg_fail
    jal   print_str
    nop
    la    $a0, msg_errno
    jal   print_kv
    move  $a1, $s6
    li    $a0, 3
    li    $v0, 4246
    syscall
    .end _start

    .type segv_handler,@function
    .ent segv_handler
segv_handler:                    # $a2 = ucontext (SA_SIGINFO)
    la    $a0, msg_segv
    jal   print_str
    nop
    lw    $a0, 160($a2)          # uc_mcontext.regs[34] = EPC
    jal   print_hex
    nop
    li    $a0, 10
    jal   print_char
    nop
    la    $a0, msg_segv_ra
    jal   print_str
    nop
    lw    $a0, 148($a2)          # uc_mcontext.regs[31] = RA
    jal   print_hex
    nop
    li    $a0, 10
    jal   print_char
    nop
    la    $a0, msg_segv_addr
    jal   print_str
    nop
    lw    $a0, 112($a2)          # uc_mcontext.regs[25]? (BadVAddr is regs[35])
    lw    $a0, 164($a2)          # uc_mcontext.regs[35] = BadVAddr
    jal   print_hex
    nop
    li    $a0, 10
    jal   print_char
    nop
    li    $a0, 99
    li    $v0, 4246
    syscall
    .end segv_handler

    .globl trace_lvl_stub
    .type trace_lvl_stub,@function
    .ent trace_lvl_stub
trace_lvl_stub:                  # replaces vtss_trace_global_module_lvl_get(group, module)
    li    $v0, 10               # VTSS_TRACE_LVL_NONE: trace output disabled
    jr    $ra
    nop
    .end trace_lvl_stub

    .type print_kv,@function
    .ent print_kv
print_kv:                        # $a0 = label, $a1 = value
    addiu $sp, $sp, -0x20
    sw    $ra, 0x1c($sp)
    sw    $s6, 0x18($sp)
    sw    $s7, 0x14($sp)
    move  $s6, $a0
    move  $s7, $a1
    jal   print_str
    move  $a0, $s6
    move  $a0, $s7
    jal   print_hex
    nop
    li    $a0, 10
    jal   print_char
    nop
    lw    $ra, 0x1c($sp)
    lw    $s6, 0x18($sp)
    lw    $s7, 0x14($sp)
    jr    $ra
    addiu $sp, $sp, 0x20
    .end print_kv

    .type print_str,@function
    .ent print_str
print_str:                       # $a0 = NUL-terminated string
    move  $t0, $a0
    move  $t1, $a0
    move  $t2, $zero
1:  lbu   $t3, 0($t1)
    beqz  $t3, 2f
    addiu $t1, $t1, 1
    addiu $t2, $t2, 1
    b     1b
    nop
2:  li    $a0, 2
    move  $a1, $t0
    move  $a2, $t2
    li    $v0, 4004
    syscall
    jr    $ra
    nop
    .end print_str

    .type print_hex,@function
    .ent print_hex
print_hex:                       # $a0 = value
    addiu $sp, $sp, -0x20
    li    $t0, 0x30
    sb    $t0, 0($sp)
    li    $t0, 0x78
    sb    $t0, 1($sp)
    move  $t1, $a0
    li    $t2, 8
    addiu $t3, $sp, 2
1:  srl   $t4, $t1, 28
    andi  $t5, $t4, 0xf
    sltiu $t6, $t5, 10
    beqz  $t6, 3f
    addiu $t7, $t5, 0x57
    addiu $t7, $t5, 0x30
3:  sb    $t7, 0($t3)
    sll   $t1, $t1, 4
    addiu $t3, $t3, 1
    addiu $t2, $t2, -1
    bnez  $t2, 1b
    nop
    li    $a0, 2
    move  $a1, $sp
    li    $a2, 10
    li    $v0, 4004
    syscall
    jr    $ra
    addiu $sp, $sp, 0x20
    .end print_hex

    .type print_char,@function
    .ent print_char
print_char:                      # $a0 = char
    addiu $sp, $sp, -0x10
    sb    $a0, 0($sp)
    li    $a0, 2
    move  $a1, $sp
    li    $a2, 1
    li    $v0, 4004
    syscall
    jr    $ra
    addiu $sp, $sp, 0x10
    .end print_char

    .section .rodata
banner:
    .asciz "[harness] hooked entry of LANCOM switch_app under qemu-mipsel (user mode)\n"
msg_note:
    .asciz "[harness] note: GOT[-0x7fd8] vtss_trace_global_module_lvl_get redirected to a stub returning 10 (trace disabled); verification code unmodified\n"
msg_argc:
    .asciz "[harness] argc = "
msg_argv1:
    .asciz "[harness] argv[1] ptr = "
msg_upx:
    .asciz "[harness] call FirmwareDownload::upx_unpack() [UPX container layer: HasDeviceData/CheckFirmware/ExtractFirmware]\n"
msg_size:
    .asciz "[harness] image bytes = "
msg_hdrcheck:
    .asciz "[harness] call mscc_vimage_hdrcheck(image, &err)\n"
msg_findtlv:
    .asciz "[harness] call mscc_vimage_find_tlv(image, &tlv, TLV_TYPE_SIGNATURE=1)\n"
msg_sigoff:
    .asciz "[harness]   signature offset in image = "
msg_siglen:
    .asciz "[harness]   signature length = "
msg_validate:
    .asciz "[harness] call mscc_vimage_validate(image, sig_ptr, sig_len)\n"
msg_fwcheck:
    .asciz "[harness] call firmware_check(image, size) [full gate]\n"
msg_rc:
    .asciz "[harness]   return value = "
msg_fail:
    .asciz "[harness] FAILED (open/mmap/read error), errno = "
msg_errno:
    .asciz "[harness]   v0 = "
msg_segv:
    .asciz "[harness] SIGSEGV inside vendor code, EPC = "
msg_segv_ra:
    .asciz "[harness]   RA = "
msg_segv_addr:
    .asciz "[harness]   BadVAddr = "
