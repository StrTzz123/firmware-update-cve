; ix3000  (ARM ELF32 LE, stripped; VA = file offset + 0x10000; capstone; PLT names from .rel.plt)
; ---- VA 0x694ac..0x695c4
000694ac  cmp      sl, #0x10
000694b0  bne      #0x69614
000694b4  bl       #0x93134
000694b8  cmp      r5, #0x80
000694bc  mov      r6, r0
000694c0  movhi    r3, r8
000694c4  addhi    ip, sp, #0x18
000694c8  addhi    lr, r8, #0x40
000694cc  bhi      #0x694e8
000694d0  ldr      r1, [pc, #0x24c]         ; [0x69724]=0x55e324 -> 'Firmware update file %s is too short, length %d!\n'
000694d4  mov      r3, r5
000694d8  mov      r2, r4
000694dc  mov      r0, #3
000694e0  bl       #0x9010c
000694e4  b        #0x69614
000694e8  ldr      r0, [r3]
000694ec  add      r3, r3, #8
000694f0  ldr      r1, [r3, #-4]
000694f4  mov      r2, ip
000694f8  cmp      r3, lr
000694fc  stm      r2!, {r0, r1}
00069500  mov      ip, r2
00069504  bne      #0x694e8
00069508  sub      r3, r5, #0x40
0006950c  add      ip, sp, #0x58
00069510  add      r3, r8, r3
00069514  add      lr, r3, #0x40
00069518  ldr      r0, [r3]
0006951c  add      r3, r3, #8
00069520  ldr      r1, [r3, #-4]
00069524  mov      r2, ip
00069528  cmp      r3, lr
0006952c  stm      r2!, {r0, r1}
00069530  mov      ip, r2
00069534  bne      #0x69518
00069538  bl       #0x97bcc
0006953c  cmp      r0, #0
00069540  beq      #0x69558
00069544  ldrb     r3, [sp, #0x30]
00069548  cmp      r3, #0
0006954c  beq      #0x69558
00069550  mov      r0, #0
00069554  bl       #0x109bc8
00069558  ldrb     r3, [sp, #0x32]
0006955c  cmp      r3, #1
00069560  ldrne    r1, [pc, #0x1c0]         ; [0x69728]=0x55e356 -> 'SS_NETMAIN_UpdateFile: error = not AntiThief version\n'
00069564  bne      #0x6960c
00069568  ldr      r2, [sp, #0x18]
0006956c  ldr      r3, [pc, #0x1b8]         ; [0x6972c]=0x12345678
00069570  cmp      r2, r3
00069574  bne      #0x69584
00069578  ldr      r3, [sp, #0x54]
0006957c  cmp      r3, r2
00069580  beq      #0x69590
00069584  ldr      r3, [sp, #0x54]
00069588  ldr      r1, [pc, #0x1a0]         ; [0x69730]=0x55e38c -> 'Unable to update firmware, invalid header flags %X %X\n'
0006958c  b        #0x694dc
00069590  ldr      r2, [sp, #0x58]
00069594  cmp      r2, r3
00069598  bne      #0x695a8
0006959c  ldr      r3, [sp, #0x94]
000695a0  cmp      r3, r2
000695a4  beq      #0x695b4
000695a8  ldr      r3, [sp, #0x94]
000695ac  ldr      r1, [pc, #0x180]         ; [0x69734]=0x55e3c3 -> 'Unable to update firmware, invalid tail flags %X %X\n'
000695b0  b        #0x694dc
000695b4  ldr      r2, [sp, #0x28]
000695b8  cmp      r2, #0
000695bc  ldreq    r1, [pc, #0x174]         ; [0x69738]=0x55e3f8 -> 'Unable to update firmware, invalid files num %d\n'
000695c0  beq      #0x69660
; ---- VA 0x69648..0x69680
00069648  ldreq    r1, [pc, #0x100]         ; [0x69750]=0x55e4b9 -> 'Unable to update firmware, invalid platform %X(%X)\n'
0006964c  beq      #0x694dc
00069650  ldr      r2, [sp, #0x20]
00069654  tst      r2, #1
00069658  bne      #0x6966c
0006965c  ldr      r1, [pc, #0xf0]          ; [0x69754]=0x55e4ed -> 'Unable to update firmware, invalid device type %X\n'
00069660  mov      r0, #3
00069664  bl       #0x9010c
00069668  b        #0x69614
0006966c  ldr      r3, [sp, #0x2c]
00069670  cmp      r5, r3
00069674  ldrne    r1, [pc, #0xdc]          ; [0x69758]=0x55e520 -> 'Invalid firmware file length %d(%u)\n'
00069678  movne    r2, r5
0006967c  bne      #0x694dc
