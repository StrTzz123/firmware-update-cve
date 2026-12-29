; ix3000  (ARM ELF32 LE, stripped; VA = file offset + 0x10000; capstone; PLT names from .rel.plt)
; ---- VA 0x685a4..0x68afc
000685a4  push     {r4, r5, r6, r7, r8, sb, sl, fp, lr}
000685a8  sub      sp, sp, #0x570
000685ac  sub      sp, sp, #4
000685b0  mov      r4, r0
000685b4  mov      r6, r2
000685b8  add      r0, sp, #0x70
000685bc  str      r1, [sp, #0x10]
000685c0  mov      r2, #0x100
000685c4  mov      r1, #0
000685c8  bl       #0x19448                 ; <- memset@plt
000685cc  mov      r1, #0
000685d0  mov      r0, r4
000685d4  bl       #0x18dd0                 ; <- access@plt
000685d8  cmp      r0, #0
000685dc  bne      #0x68638
000685e0  add      r1, sp, #0x18
000685e4  mov      r0, r4
000685e8  bl       #0x54639c
000685ec  subs     r5, r0, #0
000685f0  bne      #0x68638
000685f4  ldr      r3, [sp, #0x44]
000685f8  cmp      r6, r3
000685fc  bne      #0x68638
00068600  ldr      r1, [pc, #0x304]         ; [0x6890c]=0x546d10
00068604  mov      r0, r4
00068608  bl       #0x199dc                 ; <- fopen@plt
0006860c  subs     r7, r0, #0
00068610  ldrne    r8, [sp, #0x10]
00068614  bne      #0x68750
00068618  bl       #0x18a88                 ; <- __errno_location@plt
0006861c  ldr      r0, [r0]
00068620  bl       #0x18980                 ; <- strerror@plt
00068624  ldr      r1, [pc, #0x2e4]         ; [0x68910]=0x55eae8 -> 'check_need_update: unable to open file %s, error: %s\n'
00068628  mov      r3, r0
0006862c  mov      r2, r4
00068630  mov      r0, #3
00068634  bl       #0x9010c
00068638  ldr      r0, [pc, #0x2d4]         ; [0x68914]=0x55ed0b -> '/config/param/myparams'
0006863c  mov      r1, r4
00068640  bl       #0x19388                 ; <- strcmp@plt
00068644  cmp      r0, #0
00068648  beq      #0x68660
0006864c  ldr      r0, [pc, #0x2c4]         ; [0x68918]=0x55eb69 -> '/config/param/myparams-bak'
00068650  mov      r1, r4
00068654  bl       #0x19388                 ; <- strcmp@plt
00068658  cmp      r0, #0
0006865c  bne      #0x68670
00068660  bl       #0x924dc
00068664  ldr      r3, [pc, #0x2b0]         ; [0x6891c]=0x6dc1c4
00068668  mov      r2, #1
0006866c  str      r2, [r3]
00068670  ldr      r0, [pc, #0x2a8]         ; [0x68920]=0x55eb84 -> '/config/param/config.xml'
00068674  mov      r1, r4
00068678  bl       #0x19388                 ; <- strcmp@plt
0006867c  cmp      r0, #0
00068680  bne      #0x68694
00068684  bl       #0xefe30
00068688  ldr      r3, [pc, #0x294]         ; [0x68924]=0x6dc1cc
0006868c  mov      r2, #1
00068690  str      r2, [r3]
00068694  ldr      r1, [pc, #0x28c]         ; [0x68928]=0x58a243 -> 'config'
00068698  mov      r0, r4
0006869c  bl       #0x18578                 ; <- strstr@plt
000686a0  cmp      r0, #0
000686a4  beq      #0x686ac
000686a8  bl       #0x95814
000686ac  mov      r8, #1
000686b0  ldr      r1, [pc, #0x274]         ; [0x6892c]=0x55eb9d -> '/bin/busybox'
000686b4  sub      r3, r8, #1
000686b8  str      r3, [sp, #0x14]
000686bc  mov      r0, r4
000686c0  bl       #0x19388                 ; <- strcmp@plt
000686c4  cmp      r0, #0
000686c8  beq      #0x686d4
000686cc  mov      r0, r4
000686d0  bl       #0x929c0
000686d4  cmp      r6, #0
000686d8  bne      #0x68794
000686dc  ldr      r1, [pc, #0x24c]         ; [0x68930]=0x55ebaa -> 'EVENT:000:SS_NETMAIN_WriteFileToFlash: file %s removed\n'
000686e0  mov      r2, r4
000686e4  mov      r0, #6
000686e8  mov      r5, r6
000686ec  bl       #0x9010c
000686f0  mov      r1, #0
000686f4  add      r0, sp, #0x70
000686f8  bl       #0x18dd0                 ; <- access@plt
000686fc  cmp      r0, #0
00068700  bne      #0x6870c
00068704  add      r0, sp, #0x70
00068708  bl       #0x18e54                 ; <- unlink@plt
0006870c  ldr      r1, [pc, #0x214]         ; [0x68928]=0x58a243 -> 'config'
00068710  mov      r0, r4
00068714  bl       #0x18578                 ; <- strstr@plt
00068718  cmp      r0, #0
0006871c  beq      #0x68784
00068720  bl       #0x9581c
00068724  b        #0x68784
00068728  mov      r2, sb
0006872c  add      r1, sp, #0x170
00068730  mov      r0, r8
00068734  bl       #0x193e8                 ; <- memcmp@plt
00068738  cmp      r0, #0
0006873c  beq      #0x6874c
00068740  mov      r0, r7
00068744  bl       #0x1871c                 ; <- fclose@plt
00068748  b        #0x68638
0006874c  add      r8, r8, sb
00068750  mov      r3, r7
00068754  mov      r2, #0x400
00068758  mov      r1, #1
0006875c  add      r0, sp, #0x170
00068760  bl       #0x195f8                 ; <- fread@plt
00068764  subs     sb, r0, #0
00068768  bne      #0x68728
0006876c  mov      r0, r7
00068770  bl       #0x1871c                 ; <- fclose@plt
00068774  ldr      r1, [pc, #0x1b8]         ; [0x68934]=0x55eb1e -> 'EVENT:000:SS_NETMAIN_WriteFileToFlash: skip file %s, already'
00068778  mov      r2, r4
0006877c  mov      r0, #6
00068780  bl       #0x9010c
00068784  mov      r0, r5
00068788  add      sp, sp, #0x570
0006878c  add      sp, sp, #4
00068790  pop      {r4, r5, r6, r7, r8, sb, sl, fp, pc}
00068794  mov      r0, r4
00068798  bl       #0x930a8
0006879c  ldr      r1, [pc, #0x194]         ; [0x68938]=0x55ebe2 -> '%s.upd'
000687a0  mov      r2, r4
000687a4  add      r0, sp, #0x70
000687a8  bl       #0x19298                 ; <- sprintf@plt
000687ac  add      r0, sp, #0x70
000687b0  bl       #0x92a24
000687b4  ldr      r1, [pc, #0x180]         ; [0x6893c]=0x55ebe9 -> 'w+b'
000687b8  add      r0, sp, #0x70
000687bc  bl       #0x199dc                 ; <- fopen@plt
000687c0  subs     r3, r0, #0
000687c4  str      r3, [sp, #0xc]
000687c8  movne    r7, #0
000687cc  movne    r5, r6
000687d0  movne    sl, r7
000687d4  bne      #0x6882c
000687d8  bl       #0x18a88                 ; <- __errno_location@plt
000687dc  ldr      r0, [r0]
000687e0  bl       #0x18980                 ; <- strerror@plt
000687e4  ldr      r1, [pc, #0x154]         ; [0x68940]=0x55ebed -> 'SS_NETMAIN_WriteFileToFlash: unable to open file %s, error: '
000687e8  mov      r3, r0
000687ec  add      r2, sp, #0x70
000687f0  mov      r0, #3
000687f4  add      r8, r8, #1
000687f8  bl       #0x9010c
000687fc  mov      r0, #1
00068800  bl       #0x18614                 ; <- sleep@plt
00068804  cmp      r8, #0xb
00068808  bne      #0x686b0
0006880c  mvn      r5, #0
00068810  b        #0x686f0
00068814  subs     r5, r5, sb
00068818  add      r7, r7, sb
0006881c  beq      #0x6889c
00068820  add      sl, sl, #1
00068824  cmp      sl, #0x12c
00068828  beq      #0x6889c
0006882c  movw     r0, #0xc350
00068830  bl       #0x199c4                 ; <- usleep@plt
00068834  mov      r3, #5
00068838  sdiv     r0, sl, r3
0006883c  add      r0, r0, #0xa
00068840  uxtb     r0, r0
00068844  bl       #0x68548
00068848  ldr      r0, [sp, #0x10]
0006884c  cmp      r5, #0x8000
00068850  ldr      r3, [sp, #0xc]
00068854  movlo    fp, r5
00068858  add      r0, r0, r7
0006885c  movhs    fp, #0x8000
00068860  mov      r2, fp
00068864  mov      r1, #1
00068868  bl       #0x18e3c                 ; <- fwrite_unlocked@plt
0006886c  subs     sb, r0, #0
00068870  bgt      #0x68814
00068874  bl       #0x18a88                 ; <- __errno_location@plt
00068878  ldr      r0, [r0]
0006887c  bl       #0x18980                 ; <- strerror@plt
00068880  str      r0, [sp, #4]
00068884  mov      r3, r7
00068888  str      fp, [sp]
0006888c  add      r2, sp, #0x70
00068890  ldr      r1, [pc, #0xac]          ; [0x68944]=0x55ec2d -> 'SS_NETMAIN_WriteFileToFlash: unable to write file %s, write_'
00068894  mov      r0, #3
00068898  bl       #0x9010c
0006889c  ldr      r1, [pc, #0xa4]          ; [0x68948]=0x55ec8f -> 'SS_NETMAIN_WriteFileToFlash: %s nWriteLen=%d, nFileLen=%d\n'
000688a0  mov      r3, sb
000688a4  str      r6, [sp]
000688a8  mov      r2, r4
000688ac  mov      r0, #8
000688b0  bl       #0x9010c
000688b4  ldr      r0, [sp, #0xc]
000688b8  bl       #0x1871c                 ; <- fclose@plt
000688bc  cmp      r5, #0
000688c0  ldrne    r3, [sp, #0x14]
000688c4  movne    r2, r5
000688c8  ldrne    r1, [pc, #0x7c]          ; [0x6894c]=0x55ecca -> 'SS_NETMAIN_WriteFileToFlash err = %d Left to Write.(count = '
000688cc  bne      #0x687f0
000688d0  mov      r1, r4
000688d4  add      r0, sp, #0x70
000688d8  bl       #0x9295c
000688dc  ldr      r1, [pc, #0x6c]          ; [0x68950]=0x554ac7 -> 'en.tar'
000688e0  mov      r0, r4
000688e4  bl       #0x18578                 ; <- strstr@plt
000688e8  cmp      r0, #0
000688ec  movne    r0, #0x5f
000688f0  bne      #0x68904
000688f4  ldr      r3, [pc, #0x58]          ; [0x68954]=0x16e360
000688f8  cmp      r6, r3
000688fc  movhi    r0, #0xb4
00068900  movls    r0, #0x64
00068904  bl       #0x68548
00068908  b        #0x686f0
0006890c  subseq   r6, r4, r0, lsl sp
00068910  subseq   lr, r5, r8, ror #21
00068914  subseq   lr, r5, fp, lsl #26
00068918  subseq   lr, r5, sb, ror #22
0006891c  rsbeq    ip, sp, r4, asr #3
00068920  subseq   lr, r5, r4, lsl #23
00068924  rsbeq    ip, sp, ip, asr #3
00068928  subseq   sl, r8, r3, asr #4
0006892c  .byte    0x9d, 0xeb, 0x55, 0x00
00068930  subseq   lr, r5, sl, lsr #23
00068934  subseq   lr, r5, lr, lsl fp
00068938  subseq   lr, r5, r2, ror #23
0006893c  subseq   lr, r5, sb, ror #23
00068940  subseq   lr, r5, sp, ror #23
00068944  subseq   lr, r5, sp, lsr #24
00068948  subseq   lr, r5, pc, lsl #25
0006894c  subseq   lr, r5, sl, asr #25
00068950  subseq   r4, r5, r7, asr #21
00068954  andseq   lr, r6, r0, ror #6
00068958  push     {r3, r4, r5, r6, r7, r8, sb, sl, fp, lr}
0006895c  mov      r5, r0
00068960  ldr      r8, [pc, #0xcc]          ; [0x68a34]=0x8024f0
00068964  mov      r0, #0xa
00068968  mov      sl, r3
0006896c  mov      fp, r1
00068970  mov      sb, r2
00068974  bl       #0x68548
00068978  movw     r2, #0x1806
0006897c  mov      r1, #0
00068980  mul      r7, r2, r5
00068984  add      r4, r7, r8
00068988  mov      r0, r4
0006898c  bl       #0x19448                 ; <- memset@plt
00068990  mov      r3, #0
00068994  mov      r1, fp
00068998  strb     r3, [r4, #0x41]
0006899c  mov      r3, #0x77
000689a0  strb     r3, [r4, #0x40]
000689a4  mov      r0, r4
000689a8  bl       #0x18e84                 ; <- strcpy@plt
000689ac  add      r0, r7, #0x42
000689b0  mov      r2, sl
000689b4  add      r0, r8, r0
000689b8  mov      r1, sb
000689bc  bl       #0x18d40                 ; <- memcpy@plt
000689c0  mov      r0, r5
000689c4  bl       #0x9e61c
000689c8  uxtb     r0, r5
000689cc  bl       #0x72f20
000689d0  ldrb     r3, [r4, #0x41]
000689d4  cmp      r3, #0
000689d8  beq      #0x68a24
000689dc  ldr      r2, [pc, #0x54]          ; [0x68a38]=0x808508
000689e0  mov      r3, #0x5c
000689e4  mul      r3, r3, r5
000689e8  add      r6, r4, #0x40
000689ec  add      r3, r3, #8
000689f0  add      r3, r2, r3
000689f4  ldr      r0, [r4]
000689f8  add      r4, r4, #8
000689fc  ldr      r1, [r4, #-4]
00068a00  mov      ip, r3
00068a04  cmp      r4, r6
00068a08  stm      ip!, {r0, r1}
00068a0c  mov      r3, ip
00068a10  bne      #0x689f4
00068a14  mov      r3, #0x5c
00068a18  mla      r5, r3, r5, r2
00068a1c  mov      r3, #0
00068a20  strb     r3, [r5, #0x47]
00068a24  mov      r0, #0x64
00068a28  bl       #0x68548
00068a2c  mov      r0, #0
00068a30  pop      {r3, r4, r5, r6, r7, r8, sb, sl, fp, pc}
00068a34  strdeq   r2, r3, [r0], r0
00068a38  addeq    r8, r0, r8, lsl #10
00068a3c  push     {r4, r5, lr}
00068a40  mov      r1, #0
00068a44  sub      sp, sp, #0x84
00068a48  mov      r4, r0
00068a4c  bl       #0x18dd0                 ; <- access@plt
00068a50  subs     r1, r0, #0
00068a54  mvnne    r5, #0
00068a58  bne      #0x68ad4
00068a5c  mov      r2, #0x80
00068a60  mov      r0, sp
00068a64  bl       #0x19448                 ; <- memset@plt
00068a68  ldr      r1, [pc, #0x70]          ; [0x68ae0]=0x55e17a -> 'BEG UPDATE WEBPAGE!\n'
00068a6c  mov      r0, #5
00068a70  bl       #0x9010c
00068a74  ldr      r1, [pc, #0x68]          ; [0x68ae4]=0x55e18f -> 'EVENT:000:Find %s So extract it\n'
00068a78  mov      r2, r4
00068a7c  mov      r0, #6
00068a80  bl       #0x9010c
00068a84  ldr      r0, [pc, #0x5c]          ; [0x68ae8]=0x55e1b0 -> 'rm -Rf /web/en'
00068a88  bl       #0x18f98                 ; <- system@plt
00068a8c  ldr      r1, [pc, #0x58]          ; [0x68aec]=0x55e1bf -> 'tar zxf %s -C /web/'
00068a90  mov      r2, r4
00068a94  mov      r0, sp
00068a98  bl       #0x19298                 ; <- sprintf@plt
00068a9c  mov      r0, sp
00068aa0  bl       #0x18f98                 ; <- system@plt
00068aa4  subs     r5, r0, #0
00068aa8  movne    r0, #3
00068aac  ldrne    r1, [pc, #0x3c]          ; [0x68af0]=0x55e1d3 -> 'UPDATE WEBPAGE TAR ERROR!\n'
00068ab0  bne      #0x68ac0
00068ab4  bl       #0x95aa0
00068ab8  ldr      r1, [pc, #0x34]          ; [0x68af4]=0x55e1ee -> 'UPDATE WEBPAGE SUCCESS!\n'
00068abc  mov      r0, #5
00068ac0  bl       #0x9010c
00068ac4  ldr      r0, [pc, #0x2c]          ; [0x68af8]=0x55e207 -> 'cp /usr/privcsrSrv.pem /web/en/app.csr;cp /usr/certSrv.pem /'
00068ac8  bl       #0x18f98                 ; <- system@plt
00068acc  mov      r0, r4
00068ad0  bl       #0x18e54                 ; <- unlink@plt
00068ad4  mov      r0, r5
00068ad8  add      sp, sp, #0x84
00068adc  pop      {r4, r5, pc}
00068ae0  subseq   lr, r5, sl, ror r1
00068ae4  subseq   lr, r5, pc, lsl #3
00068ae8  ldrheq   lr, [r5], #-0x10
00068aec  ldrheq   lr, [r5], #-0x1f
00068af0  ldrsbeq  lr, [r5], #-0x13
00068af4  subseq   lr, r5, lr, ror #3
00068af8  subseq   lr, r5, r7, lsl #4
