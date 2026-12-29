; ix3000  (ARM ELF32 LE, stripped; VA = file offset + 0x10000; capstone; PLT names from .rel.plt)
; ---- VA 0x69034..0x69308
00069034  push     {r4, r5, r6, r7, r8, sb, sl, fp, lr}
00069038  mov      r4, r0
0006903c  ldr      sl, [pc, #0x28c]         ; [0x692d0]=0x55e812 -> 'S10mpp'
00069040  sub      sp, sp, #0x18c
00069044  mov      sb, r1
00069048  mov      r2, #0x80
0006904c  mov      r1, #0
00069050  add      r0, sp, #8
00069054  mov      r8, #0
00069058  bl       #0x19448                 ; <- memset@plt
0006905c  ldr      r3, [r4, #0x10]
00069060  add      r6, sb, #0x140
00069064  mov      r4, r8
00069068  str      r3, [sp]
0006906c  ldr      r3, [sp]
00069070  cmp      r8, r3
00069074  blt      #0x69098
00069078  ldr      r1, [pc, #0x254]         ; [0x692d4]=0x55e8d1 -> 'UPDATE PathFileEx DONE!\n'
0006907c  mov      r0, #7
00069080  bl       #0x9010c
00069084  adds     r0, r4, #0
00069088  movne    r0, #1
0006908c  rsb      r0, r0, #0
00069090  add      sp, sp, #0x18c
00069094  pop      {r4, r5, r6, r7, r8, sb, sl, fp, pc}
00069098  ldr      r7, [r6, #-0x80]
0006909c  mov      r2, #0x80
000690a0  ldr      r5, [r6, #-0x7c]
000690a4  sub      r1, r6, #0x100
000690a8  ldr      fp, [r6, #-0x78]
000690ac  add      r0, sp, #8
000690b0  bl       #0x18d40                 ; <- memcpy@plt
000690b4  mov      r3, #0
000690b8  add      r0, sp, #8
000690bc  strb     r3, [sp, #0x87]
000690c0  bl       #0x190ac                 ; <- strlen@plt
000690c4  str      r0, [sp, #4]
000690c8  mov      r1, #0x5c
000690cc  add      r0, sp, #8
000690d0  bl       #0x18a4c                 ; <- strchr@plt
000690d4  ldr      r3, [sp, #4]
000690d8  sub      r3, r3, #1
000690dc  cmp      r3, #0xff
000690e0  cmpls    r0, #0
000690e4  beq      #0x6910c
000690e8  ldr      r1, [pc, #0x1e8]         ; [0x692d8]=0x55e7ca -> 'SS_NETMAIN_Update_PathFileEx: file = %s failure(count = %d)\n'
000690ec  add      r4, r4, #1
000690f0  mov      r3, r4
000690f4  add      r2, sp, #8
000690f8  mov      r0, #3
000690fc  bl       #0x9010c
00069100  add      r8, r8, #1
00069104  add      r6, r6, #0x100
00069108  b        #0x6906c
0006910c  ldr      r1, [pc, #0x1c8]         ; [0x692dc]=0x55e807 -> 'ix3000-bak'
00069110  add      r0, sp, #8
00069114  bl       #0x18578                 ; <- strstr@plt
00069118  cmp      r0, #0
0006911c  bne      #0x69134
00069120  mov      r1, sl
00069124  add      r0, sp, #8
00069128  bl       #0x18578                 ; <- strstr@plt
0006912c  cmp      r0, #0
00069130  beq      #0x69148
00069134  ldr      r1, [pc, #0x1a4]         ; [0x692e0]=0x55e819 -> 'update file skip %s\n'
00069138  add      r2, sp, #8
0006913c  mov      r0, #4
00069140  bl       #0x9010c
00069144  b        #0x69100
00069148  cmp      fp, #0xa
0006914c  bne      #0x69168
00069150  add      r1, sp, #8
00069154  sub      r0, r6, #0x74
00069158  bl       #0x69008
0006915c  cmp      r0, #0
00069160  bge      #0x69264
00069164  b        #0x69280
00069168  ldr      r1, [pc, #0x174]         ; [0x692e4]=0x55e5bd -> 'ix3000.tar'
0006916c  add      r0, sp, #8
00069170  add      r5, sb, r5
00069174  bl       #0x18578                 ; <- strstr@plt
00069178  cmp      r0, #0
0006917c  beq      #0x69194
00069180  mov      r2, r7
00069184  mov      r1, r5
00069188  add      r0, sp, #8
0006918c  bl       #0x68c28
00069190  b        #0x6915c
00069194  ldr      r1, [pc, #0x14c]         ; [0x692e8]=0x554ac7 -> 'en.tar'
00069198  add      r0, sp, #8
0006919c  bl       #0x18578                 ; <- strstr@plt
000691a0  cmp      r0, #0
000691a4  beq      #0x691bc
000691a8  mov      r2, r7
000691ac  mov      r1, r5
000691b0  add      r0, sp, #8
000691b4  bl       #0x68afc
000691b8  b        #0x6915c
000691bc  ldr      r1, [pc, #0x128]         ; [0x692ec]=0x55e82e -> 'uImage'
000691c0  add      r0, sp, #8
000691c4  bl       #0x18578                 ; <- strstr@plt
000691c8  cmp      r0, #0
000691cc  beq      #0x691e4
000691d0  mov      r2, r7
000691d4  mov      r1, r5
000691d8  add      r0, sp, #8
000691dc  bl       #0x68d6c
000691e0  b        #0x6915c
000691e4  ldr      r1, [pc, #0x104]         ; [0x692f0]=0x55e835 -> 'rootfs.part'
000691e8  add      r0, sp, #8
000691ec  bl       #0x18578                 ; <- strstr@plt
000691f0  cmp      r0, #0
000691f4  beq      #0x6920c
000691f8  mov      r2, r7
000691fc  mov      r1, r5
00069200  add      r0, sp, #8
00069204  bl       #0x68eb0
00069208  b        #0x6915c
0006920c  ldr      r1, [pc, #0xe0]          ; [0x692f4]=0x55e846 -> 'run_once.sh'
00069210  add      r0, sp, #8
00069214  bl       #0x19388                 ; <- strcmp@plt
00069218  cmp      r0, #0
0006921c  mov      r2, r7
00069220  mov      r1, r5
00069224  bne      #0x69270
00069228  ldr      r0, [pc, #0xc8]          ; [0x692f8]=0x55e841 -> '/tmp/run_once.sh'
0006922c  bl       #0x685a4
00069230  cmp      r0, #0
00069234  bne      #0x6915c
00069238  mov      r1, r0
0006923c  mov      r2, #0x100
00069240  add      r0, sp, #0x88
00069244  bl       #0x19448                 ; <- memset@plt
00069248  ldr      r3, [pc, #0xa8]          ; [0x692f8]=0x55e841 -> '/tmp/run_once.sh'
0006924c  add      r0, sp, #0x88
00069250  ldr      r1, [pc, #0xa4]          ; [0x692fc]=0x55e852 -> 'chmod a+x %s;sh %s &'
00069254  mov      r2, r3
00069258  bl       #0x19298                 ; <- sprintf@plt
0006925c  add      r0, sp, #0x88
00069260  bl       #0x18f98                 ; <- system@plt
00069264  movw     r0, #0x2710
00069268  bl       #0x199c4                 ; <- usleep@plt
0006926c  b        #0x69100
00069270  add      r0, sp, #8
00069274  bl       #0x685a4
00069278  cmp      r0, #0
0006927c  bge      #0x6929c
00069280  ldr      r1, [pc, #0x78]          ; [0x69300]=0x55e867 -> 'SS_NETMAIN_Update_PathFileEx: %s failure(count = %d)\n'
00069284  add      r4, r4, #1
00069288  mov      r3, r4
0006928c  add      r2, sp, #8
00069290  mov      r0, #3
00069294  bl       #0x9010c
00069298  b        #0x69264
0006929c  mov      r1, #0
000692a0  add      r0, sp, #8
000692a4  bl       #0x18dd0                 ; <- access@plt
000692a8  cmp      r0, #0
000692ac  bne      #0x692bc
000692b0  movw     r1, #0x1ff
000692b4  add      r0, sp, #8
000692b8  bl       #0x19100                 ; <- chmod@plt
000692bc  ldr      r1, [pc, #0x40]          ; [0x69304]=0x55e89d -> 'EVENT:000:SS_NETMAIN_Update_PathFileEx: %s success\n'
000692c0  add      r2, sp, #8
000692c4  mov      r0, #6
000692c8  bl       #0x9010c
000692cc  b        #0x69264
000692d0  subseq   lr, r5, r2, lsl r8
000692d4  ldrsbeq  lr, [r5], #-0x81
000692d8  subseq   lr, r5, sl, asr #15
000692dc  subseq   lr, r5, r7, lsl #16
000692e0  subseq   lr, r5, sb, lsl r8
000692e4  ldrheq   lr, [r5], #-0x5d
000692e8  subseq   r4, r5, r7, asr #21
000692ec  subseq   lr, r5, lr, lsr #16
000692f0  subseq   lr, r5, r5, lsr r8
000692f4  subseq   lr, r5, r6, asr #16
000692f8  subseq   lr, r5, r1, asr #16
000692fc  subseq   lr, r5, r2, asr r8
00069300  subseq   lr, r5, r7, ror #16
00069304  .byte    0x9d, 0xe8, 0x55, 0x00
