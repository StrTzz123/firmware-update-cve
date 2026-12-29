2018f0f8  e92d4fe0  push     {r5, r6, r7, r8, sb, sl, fp, lr}         
2018f0fc  e24dd028  sub      sp, sp, #0x28                            
2018f100  e3a06000  mov      r6, #0                                   
2018f104  e3a00002  mov      r0, #2                                   
2018f108  e3a01001  mov      r1, #1                                   
2018f10c  e3a02006  mov      r2, #6                                   
2018f110  eb012080  bl       #0x201d7318                              
2018f114  e1a0a000  mov      sl, r0                                   
2018f118  e28d0008  add      r0, sp, #8                               
2018f11c  e3a01010  mov      r1, #0x10                                
2018f120  eb0231cd  bl       #0x2021b85c                              
2018f124  e3a0c010  mov      ip, #0x10                                
2018f128  e5cdc008  strb     ip, [sp, #8]                             
2018f12c  e3a03002  mov      r3, #2                                   
2018f130  e5cd3009  strb     r3, [sp, #9]                             
2018f134  e3a0c000  mov      ip, #0                                   
2018f138  e58dc00c  str      ip, [sp, #0xc]                           
2018f13c  e59f38b0  ldr      r3, [pc, #0x8b0]                         ; [0x2018f9f4]=0xff03
2018f140  e1cd30ba  strh     r3, [sp, #0xa]                           
2018f144  e28d1008  add      r1, sp, #8                               
2018f148  e1a0000a  mov      r0, sl                                   
2018f14c  e3a02010  mov      r2, #0x10                                
2018f150  eb012098  bl       #0x201d73b8                              
2018f154  e1a0000a  mov      r0, sl                                   
2018f158  e3a01001  mov      r1, #1                                   
2018f15c  eb0120b2  bl       #0x201d742c                              
2018f160  e3a0c010  mov      ip, #0x10                                
2018f164  e58dc004  str      ip, [sp, #4]                             
2018f168  e28d1018  add      r1, sp, #0x18                            
2018f16c  e28d2004  add      r2, sp, #4                               
2018f170  e1a0000a  mov      r0, sl                                   
2018f174  eb0120c5  bl       #0x201d7490                              
2018f178  e1a09000  mov      sb, r0                                   
2018f17c  e59f1874  ldr      r1, [pc, #0x874]                         ; [0x2018f9f8]=0x2029a6f0
2018f180  e1a00009  mov      r0, sb                                   
2018f184  e3a0280e  mov      r2, #0xe0000                             
2018f188  e3a03000  mov      r3, #0                                   
2018f18c  eb0121b0  bl       #0x201d7854                              
2018f190  e1a0b000  mov      fp, r0                                   
2018f194  e3a0c000  mov      ip, #0                                   
2018f198  e58dc000  str      ip, [sp]                                 
2018f19c  e59f3854  ldr      r3, [pc, #0x854]                         ; [0x2018f9f8]=0x2029a6f0
2018f1a0  e083300b  add      r3, r3, fp                               
2018f1a4  e3a0c000  mov      ip, #0                                   
2018f1a8  e5c3c000  strb     ip, [r3]                                 
2018f1ac  e59f0844  ldr      r0, [pc, #0x844]                         ; [0x2018f9f8]=0x2029a6f0
2018f1b0  e59f1844  ldr      r1, [pc, #0x844]                         ; [0x2018f9fc]=0x2025a1a7 "Updata dm642 rom, device : IPQAM3.0, filesize = %d."
2018f1b4  e1a0200d  mov      r2, sp                                   
2018f1b8  eb01ce73  bl       #0x20202b8c                              
2018f1bc  e59dc000  ldr      ip, [sp]                                 
2018f1c0  e35c0000  cmp      ip, #0                                   
2018f1c4  0a000002  beq      #0x2018f1d4                              
2018f1c8  e59dc000  ldr      ip, [sp]                                 
2018f1cc  e35c080e  cmp      ip, #0xe0000                             
2018f1d0  da00001a  ble      #0x2018f240                              
2018f1d4  e59f081c  ldr      r0, [pc, #0x81c]                         ; [0x2018f9f8]=0x2029a6f0
2018f1d8  e59f1820  ldr      r1, [pc, #0x820]                         ; [0x2018fa00]=0x2025a1db "Updata dm642 rom, device : IPQAM3.0_loader, filesize = %d."
2018f1dc  e1a0200d  mov      r2, sp                                   
2018f1e0  eb01ce69  bl       #0x20202b8c                              
2018f1e4  e59d3000  ldr      r3, [sp]                                 
2018f1e8  e3530000  cmp      r3, #0                                   
2018f1ec  0a000002  beq      #0x2018f1fc                              
2018f1f0  e59dc000  ldr      ip, [sp]                                 
2018f1f4  e35c0a03  cmp      ip, #0x3000                              
2018f1f8  da00000d  ble      #0x2018f234                              
2018f1fc  e59d2000  ldr      r2, [sp]                                 
2018f200  e59f07fc  ldr      r0, [pc, #0x7fc]                         ; [0x2018fa04]=0x2037a700
2018f204  e59f17fc  ldr      r1, [pc, #0x7fc]                         ; [0x2018fa08]=0x2025a216
2018f208  eb01ca0a  bl       #0x20201a38                              
2018f20c  e59f07f0  ldr      r0, [pc, #0x7f0]                         ; [0x2018fa04]=0x2037a700
2018f210  eb01bba3  bl       #0x201fe0a4                              
2018f214  e1a02000  mov      r2, r0                                   
2018f218  e59f17e4  ldr      r1, [pc, #0x7e4]                         ; [0x2018fa04]=0x2037a700
2018f21c  e1a00009  mov      r0, sb                                   
2018f220  e3a03000  mov      r3, #0                                   
2018f224  eb012126  bl       #0x201d76c4                              
2018f228  e1a00009  mov      r0, sb                                   
2018f22c  eb01d413  bl       #0x20204280                              
2018f230  eaffffca  b        #0x2018f160                              
2018f234  e3a06001  mov      r6, #1                                   
2018f238  e3a05201  mov      r5, #0x10000000                          
2018f23c  ea000001  b        #0x2018f248                              
2018f240  e3a06000  mov      r6, #0                                   
2018f244  e59f57c0  ldr      r5, [pc, #0x7c0]                         ; [0x2018fa0c]=0x10020000
2018f248  e59f07b4  ldr      r0, [pc, #0x7b4]                         ; [0x2018fa04]=0x2037a700
2018f24c  e59f17bc  ldr      r1, [pc, #0x7bc]                         ; [0x2018fa10]=0x2025a22b
2018f250  eb01bb3a  bl       #0x201fdf40                              
2018f254  e59f07a8  ldr      r0, [pc, #0x7a8]                         ; [0x2018fa04]=0x2037a700
2018f258  eb01bb91  bl       #0x201fe0a4                              
2018f25c  e1a02000  mov      r2, r0                                   
2018f260  e59f179c  ldr      r1, [pc, #0x79c]                         ; [0x2018fa04]=0x2037a700
2018f264  e1a00009  mov      r0, sb                                   
2018f268  e3a03000  mov      r3, #0                                   
2018f26c  eb012114  bl       #0x201d76c4                              
2018f270  e3a08000  mov      r8, #0                                   
2018f274  e59dc000  ldr      ip, [sp]                                 
2018f278  e04c2008  sub      r2, ip, r8                               
2018f27c  e59f3774  ldr      r3, [pc, #0x774]                         ; [0x2018f9f8]=0x2029a6f0
2018f280  e0831008  add      r1, r3, r8                               
2018f284  e1a00009  mov      r0, sb                                   
2018f288  e3a03000  mov      r3, #0                                   
2018f28c  eb012170  bl       #0x201d7854                              
2018f290  e1a07000  mov      r7, r0                                   
2018f294  e3570000  cmp      r7, #0                                   
2018f298  ca00000a  bgt      #0x2018f2c8                              
2018f29c  e59f0760  ldr      r0, [pc, #0x760]                         ; [0x2018fa04]=0x2037a700
2018f2a0  e59f176c  ldr      r1, [pc, #0x76c]                         ; [0x2018fa14]=0x2025a240
2018f2a4  eb01bb25  bl       #0x201fdf40                              
2018f2a8  e59f0754  ldr      r0, [pc, #0x754]                         ; [0x2018fa04]=0x2037a700
2018f2ac  eb01bb7c  bl       #0x201fe0a4                              
2018f2b0  e1a02000  mov      r2, r0                                   
2018f2b4  e59f1748  ldr      r1, [pc, #0x748]                         ; [0x2018fa04]=0x2037a700
2018f2b8  e1a00009  mov      r0, sb                                   
2018f2bc  e3a03000  mov      r3, #0                                   
2018f2c0  eb0120ff  bl       #0x201d76c4                              
2018f2c4  ea0000ad  b        #0x2018f580                              
2018f2c8  e0888007  add      r8, r8, r7                               
2018f2cc  e1a03008  mov      r3, r8                                   
2018f2d0  e59dc000  ldr      ip, [sp]                                 
2018f2d4  e153000c  cmp      r3, ip                                   
2018f2d8  1affffe5  bne      #0x2018f274                              
2018f2dc  e59f0720  ldr      r0, [pc, #0x720]                         ; [0x2018fa04]=0x2037a700
2018f2e0  e59f1730  ldr      r1, [pc, #0x730]                         ; [0x2018fa18]=0x2025a250
2018f2e4  eb01bb15  bl       #0x201fdf40                              
2018f2e8  e59f0714  ldr      r0, [pc, #0x714]                         ; [0x2018fa04]=0x2037a700
2018f2ec  eb01bb6c  bl       #0x201fe0a4                              
2018f2f0  e1a02000  mov      r2, r0                                   
2018f2f4  e59f1708  ldr      r1, [pc, #0x708]                         ; [0x2018fa04]=0x2037a700
2018f2f8  e1a00009  mov      r0, sb                                   
2018f2fc  e3a03000  mov      r3, #0                                   
2018f300  eb0120ef  bl       #0x201d76c4                              
2018f304  e59f06f8  ldr      r0, [pc, #0x6f8]                         ; [0x2018fa04]=0x2037a700
2018f308  e59f170c  ldr      r1, [pc, #0x70c]                         ; [0x2018fa1c]=0x2025a263
2018f30c  eb01bb0b  bl       #0x201fdf40                              
2018f310  e59f06ec  ldr      r0, [pc, #0x6ec]                         ; [0x2018fa04]=0x2037a700
2018f314  eb01bb62  bl       #0x201fe0a4                              
2018f318  e1a02000  mov      r2, r0                                   
2018f31c  e59f16e0  ldr      r1, [pc, #0x6e0]                         ; [0x2018fa04]=0x2037a700
2018f320  e1a00009  mov      r0, sb                                   
2018f324  e3a03000  mov      r3, #0                                   
2018f328  eb0120e5  bl       #0x201d76c4                              
2018f32c  e59f06d0  ldr      r0, [pc, #0x6d0]                         ; [0x2018fa04]=0x2037a700
2018f330  e59f16e8  ldr      r1, [pc, #0x6e8]                         ; [0x2018fa20]=0x2025a272
2018f334  eb01bb01  bl       #0x201fdf40                              
2018f338  e59f06c4  ldr      r0, [pc, #0x6c4]                         ; [0x2018fa04]=0x2037a700
2018f33c  eb01bb58  bl       #0x201fe0a4                              
2018f340  e1a02000  mov      r2, r0                                   
2018f344  e59f16b8  ldr      r1, [pc, #0x6b8]                         ; [0x2018fa04]=0x2037a700
2018f348  e1a00009  mov      r0, sb                                   
2018f34c  e3a03000  mov      r3, #0                                   
2018f350  eb0120db  bl       #0x201d76c4                              
2018f354  e3560000  cmp      r6, #0                                   
2018f358  1a000021  bne      #0x2018f3e4                              
2018f35c  e3a07000  mov      r7, #0                                   
2018f360  e3570007  cmp      r7, #7                                   
2018f364  aa000040  bge      #0x2018f46c                              
2018f368  e59fc69c  ldr      ip, [pc, #0x69c]                         ; [0x2018fa0c]=0x10020000
2018f36c  e08c0887  add      r0, ip, r7, lsl #17                      
2018f370  ebfff77d  bl       #0x2018d16c                              
2018f374  e3700001  cmn      r0, #1                                   
2018f378  1a00000b  bne      #0x2018f3ac                              
2018f37c  e59f0680  ldr      r0, [pc, #0x680]                         ; [0x2018fa04]=0x2037a700
2018f380  e59f169c  ldr      r1, [pc, #0x69c]                         ; [0x2018fa24]=0x2025a2a7
2018f384  e1a02007  mov      r2, r7                                   
2018f388  eb01c9aa  bl       #0x20201a38                              
2018f38c  e59f0670  ldr      r0, [pc, #0x670]                         ; [0x2018fa04]=0x2037a700
2018f390  eb01bb43  bl       #0x201fe0a4                              
2018f394  e1a02000  mov      r2, r0                                   
2018f398  e59f1664  ldr      r1, [pc, #0x664]                         ; [0x2018fa04]=0x2037a700
2018f39c  e1a00009  mov      r0, sb                                   
2018f3a0  e3a03000  mov      r3, #0                                   
2018f3a4  eb0120c6  bl       #0x201d76c4                              
2018f3a8  ea000074  b        #0x2018f580                              
2018f3ac  e59f0650  ldr      r0, [pc, #0x650]                         ; [0x2018fa04]=0x2037a700
2018f3b0  e59f1670  ldr      r1, [pc, #0x670]                         ; [0x2018fa28]=0x2025a2dc "."
2018f3b4  eb01bae1  bl       #0x201fdf40                              
2018f3b8  e59f0644  ldr      r0, [pc, #0x644]                         ; [0x2018fa04]=0x2037a700
2018f3bc  eb01bb38  bl       #0x201fe0a4                              
2018f3c0  e1a02000  mov      r2, r0                                   
2018f3c4  e59f1638  ldr      r1, [pc, #0x638]                         ; [0x2018fa04]=0x2037a700
2018f3c8  e1a00009  mov      r0, sb                                   
2018f3cc  e3a03000  mov      r3, #0                                   
2018f3d0  eb0120bb  bl       #0x201d76c4                              
2018f3d4  e3a00001  mov      r0, #1                                   
2018f3d8  eb02be65  bl       #0x2023ed74                              
2018f3dc  e2877001  add      r7, r7, #1                               
2018f3e0  eaffffde  b        #0x2018f360                              
2018f3e4  e3a07000  mov      r7, #0                                   
2018f3e8  e3570000  cmp      r7, #0                                   
2018f3ec  ca00001e  bgt      #0x2018f46c                              
2018f3f0  e3a0c201  mov      ip, #0x10000000                          
2018f3f4  e08c0887  add      r0, ip, r7, lsl #17                      
2018f3f8  ebfff75b  bl       #0x2018d16c                              
2018f3fc  e3700001  cmn      r0, #1                                   
2018f400  1a00000b  bne      #0x2018f434                              
2018f404  e59f05f8  ldr      r0, [pc, #0x5f8]                         ; [0x2018fa04]=0x2037a700
2018f408  e59f161c  ldr      r1, [pc, #0x61c]                         ; [0x2018fa2c]=0x2025a2de
2018f40c  e1a02007  mov      r2, r7                                   
2018f410  eb01c988  bl       #0x20201a38                              
2018f414  e59f05e8  ldr      r0, [pc, #0x5e8]                         ; [0x2018fa04]=0x2037a700
2018f418  eb01bb21  bl       #0x201fe0a4                              
2018f41c  e1a02000  mov      r2, r0                                   
2018f420  e59f15dc  ldr      r1, [pc, #0x5dc]                         ; [0x2018fa04]=0x2037a700
2018f424  e1a00009  mov      r0, sb                                   
2018f428  e3a03000  mov      r3, #0                                   
2018f42c  eb0120a4  bl       #0x201d76c4                              
2018f430  ea000052  b        #0x2018f580                              
2018f434  e59f05c8  ldr      r0, [pc, #0x5c8]                         ; [0x2018fa04]=0x2037a700
2018f438  e59f15f0  ldr      r1, [pc, #0x5f0]                         ; [0x2018fa30]=0x2025a314 "."
2018f43c  eb01babf  bl       #0x201fdf40                              
2018f440  e59f05bc  ldr      r0, [pc, #0x5bc]                         ; [0x2018fa04]=0x2037a700
2018f444  eb01bb16  bl       #0x201fe0a4                              
2018f448  e1a02000  mov      r2, r0                                   
2018f44c  e59f15b0  ldr      r1, [pc, #0x5b0]                         ; [0x2018fa04]=0x2037a700
2018f450  e1a00009  mov      r0, sb                                   
2018f454  e3a03000  mov      r3, #0                                   
2018f458  eb012099  bl       #0x201d76c4                              
2018f45c  e3a00001  mov      r0, #1                                   
2018f460  eb02be43  bl       #0x2023ed74                              
2018f464  e2877001  add      r7, r7, #1                               
2018f468  eaffffde  b        #0x2018f3e8                              
2018f46c  e59f0590  ldr      r0, [pc, #0x590]                         ; [0x2018fa04]=0x2037a700
2018f470  e59f15bc  ldr      r1, [pc, #0x5bc]                         ; [0x2018fa34]=0x2025a316
2018f474  eb01bab1  bl       #0x201fdf40                              
2018f478  e59f0584  ldr      r0, [pc, #0x584]                         ; [0x2018fa04]=0x2037a700
2018f47c  eb01bb08  bl       #0x201fe0a4                              
2018f480  e1a02000  mov      r2, r0                                   
2018f484  e59f1578  ldr      r1, [pc, #0x578]                         ; [0x2018fa04]=0x2037a700
2018f488  e1a00009  mov      r0, sb                                   
2018f48c  e3a03000  mov      r3, #0                                   
2018f490  eb01208b  bl       #0x201d76c4                              
2018f494  e3a07000  mov      r7, #0                                   
2018f498  e1a0c007  mov      ip, r7                                   
2018f49c  e59d3000  ldr      r3, [sp]                                 
2018f4a0  e15c0003  cmp      ip, r3                                   
2018f4a4  aa000028  bge      #0x2018f54c                              
2018f4a8  e59fc548  ldr      ip, [pc, #0x548]                         ; [0x2018f9f8]=0x2029a6f0
2018f4ac  e19c10b7  ldrh     r1, [ip, r7]                             
2018f4b0  e0850007  add      r0, r5, r7                               
2018f4b4  ebfff734  bl       #0x2018d18c                              
2018f4b8  e3700001  cmn      r0, #1                                   
2018f4bc  1a00000b  bne      #0x2018f4f0                              
2018f4c0  e59f053c  ldr      r0, [pc, #0x53c]                         ; [0x2018fa04]=0x2037a700
2018f4c4  e59f156c  ldr      r1, [pc, #0x56c]                         ; [0x2018fa38]=0x2025a32b
2018f4c8  e1a02007  mov      r2, r7                                   
2018f4cc  eb01c959  bl       #0x20201a38                              
2018f4d0  e59f052c  ldr      r0, [pc, #0x52c]                         ; [0x2018fa04]=0x2037a700
2018f4d4  eb01baf2  bl       #0x201fe0a4                              
2018f4d8  e1a02000  mov      r2, r0                                   
2018f4dc  e59f1520  ldr      r1, [pc, #0x520]                         ; [0x2018fa04]=0x2037a700
2018f4e0  e1a00009  mov      r0, sb                                   
2018f4e4  e3a03000  mov      r3, #0                                   
2018f4e8  eb012075  bl       #0x201d76c4                              
2018f4ec  ea000023  b        #0x2018f580                              
2018f4f0  e59f1544  ldr      r1, [pc, #0x544]                         ; [0x2018fa3c]=0xffff
2018f4f4  e3570000  cmp      r7, #0                                   
2018f4f8  e0070001  and      r0, r7, r1                               
2018f4fc  b2670000  rsblt    r0, r7, #0                               
2018f500  b0000001  andlt    r0, r0, r1                               
2018f504  b2600000  rsblt    r0, r0, #0                               
2018f508  e1a0c000  mov      ip, r0                                   
2018f50c  e35c0000  cmp      ip, #0                                   
2018f510  1a00000b  bne      #0x2018f544                              
2018f514  e59f04e8  ldr      r0, [pc, #0x4e8]                         ; [0x2018fa04]=0x2037a700
2018f518  e59f1520  ldr      r1, [pc, #0x520]                         ; [0x2018fa40]=0x2025a35d "."
2018f51c  eb01ba87  bl       #0x201fdf40                              
2018f520  e59f04dc  ldr      r0, [pc, #0x4dc]                         ; [0x2018fa04]=0x2037a700
2018f524  eb01bade  bl       #0x201fe0a4                              
2018f528  e1a02000  mov      r2, r0                                   
2018f52c  e59f14d0  ldr      r1, [pc, #0x4d0]                         ; [0x2018fa04]=0x2037a700
2018f530  e1a00009  mov      r0, sb                                   
2018f534  e3a03000  mov      r3, #0                                   
2018f538  eb012061  bl       #0x201d76c4                              
2018f53c  e3a00001  mov      r0, #1                                   
2018f540  eb02be0b  bl       #0x2023ed74                              
2018f544  e2877002  add      r7, r7, #2                               
2018f548  eaffffd2  b        #0x2018f498                              
2018f54c  e59f04b0  ldr      r0, [pc, #0x4b0]                         ; [0x2018fa04]=0x2037a700
2018f550  e59f14ec  ldr      r1, [pc, #0x4ec]                         ; [0x2018fa44]=0x2025a35f
2018f554  eb01ba79  bl       #0x201fdf40                              
2018f558  e59f04a4  ldr      r0, [pc, #0x4a4]                         ; [0x2018fa04]=0x2037a700
2018f55c  eb01bad0  bl       #0x201fe0a4                              
2018f560  e1a02000  mov      r2, r0                                   
2018f564  e59f1498  ldr      r1, [pc, #0x498]                         ; [0x2018fa04]=0x2037a700
2018f568  e1a00009  mov      r0, sb                                   
2018f56c  e3a03000  mov      r3, #0                                   
2018f570  eb012053  bl       #0x201d76c4                              
2018f574  e3a000c8  mov      r0, #0xc8                                
2018f578  eb02bdfd  bl       #0x2023ed74                              
2018f57c  ebfff54a  bl       #0x2018caac                              
2018f580  e3590000  cmp      sb, #0                                   
2018f584  da000001  ble      #0x2018f590                              
2018f588  e1a00009  mov      r0, sb                                   
2018f58c  eb01d33b  bl       #0x20204280                              
2018f590  e3a00ffa  mov      r0, #0x3e8                               
2018f594  eb02bdf6  bl       #0x2023ed74                              
2018f598  eafffef0  b        #0x2018f160                              
2018f59c  e28dd028  add      sp, sp, #0x28                            
2018f5a0  e8bd8fe0  pop      {r5, r6, r7, r8, sb, sl, fp, pc}         
