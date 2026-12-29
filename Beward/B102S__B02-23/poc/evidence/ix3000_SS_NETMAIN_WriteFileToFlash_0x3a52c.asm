---- VA 0x3a52c..0x3a640 (segment va=0x8000 fileoff=0x0 -> file 0x3252c)
0003a52c  push     {r4, r5, r6, r7, r8, sb, sl, fp, lr}    
0003a530  sub      sp, sp, #0x11c                          
0003a534  mov      r4, r0                                  
0003a538  str      r1, [sp, #0x14]                         
0003a53c  mov      sb, r2                                  
0003a540  mov      r1, #0                                  
0003a544  mov      r2, #0x100                              
0003a548  add      r0, sp, #0x18                           
0003a54c  bl       #0xf600                                 
0003a550  ldr      r0, [pc, #0x2a4]                            ; [0x3a7fc] = 0x27793f  -> '/config/param/myparams'
0003a554  mov      r1, r4                                  
0003a558  bl       #0x17375c                               
0003a55c  cmp      r0, #0                                  
0003a560  beq      #0x3a578                                
0003a564  ldr      r0, [pc, #0x294]                            ; [0x3a800] = 0x277956  -> '/config/param/myparams-bak'
0003a568  mov      r1, r4                                  
0003a56c  bl       #0x17375c                               
0003a570  cmp      r0, #0                                  
0003a574  bne      #0x3a588                                
0003a578  bl       #0x62644                                
0003a57c  ldr      r3, [pc, #0x280]                            ; [0x3a804] = 0x375880
0003a580  mov      r2, #1                                  
0003a584  str      r2, [r3]                                
0003a588  mov      r8, #1                                  
0003a58c  mov      sl, #0                                  
0003a590  sub      r3, r8, #1                              
0003a594  ldr      r0, [pc, #0x26c]                            ; [0x3a808] = 0x2710
0003a598  str      r3, [sp, #0x10]                         
0003a59c  bl       #0xebc8                                 
0003a5a0  mov      r0, r4                                  
0003a5a4  ldr      r1, [pc, #0x260]                            ; [0x3a80c] = 0x278893  -> 'config'
0003a5a8  bl       #0xf990                                 
0003a5ac  cmp      r0, #0                                  
0003a5b0  beq      #0x3a5b8                                
0003a5b4  bl       #0x66eb8                                
0003a5b8  mov      r0, r4                                  
0003a5bc  bl       #0x65e08                                
0003a5c0  cmp      sb, #0                                  
0003a5c4  bne      #0x3a5f4                                
0003a5c8  mov      r0, r4                                  
0003a5cc  ldr      r1, [pc, #0x238]                            ; [0x3a80c] = 0x278893  -> 'config'
0003a5d0  bl       #0xf990                                 
0003a5d4  cmp      r0, #0                                  
0003a5d8  beq      #0x3a5e0                                
0003a5dc  bl       #0x66e3c                                
0003a5e0  mov      r0, #6                                  
0003a5e4  ldr      r1, [pc, #0x224]                            ; [0x3a810] = 0x277971  -> 'SS_NETMAIN_WriteFileToFlash: file %s removed\\n'
0003a5e8  mov      r2, r4                                  
0003a5ec  bl       #0x61928                                
0003a5f0  b        #0x3a7ac                                
0003a5f4  add      r5, sp, #0x18                           
0003a5f8  mov      r0, r4                                  
0003a5fc  bl       #0x65ff4                                
0003a600  mov      r0, r5                                  
0003a604  ldr      r1, [pc, #0x208]                            ; [0x3a814] = 0x27799f  -> '%s.upd'
0003a608  mov      r2, r4                                  
0003a60c  bl       #0xf7d4                                 
0003a610  mov      r0, r5                                  
0003a614  ldr      r1, [pc, #0x1fc]                            ; [0x3a818] = 0x2779a6  -> 'w+b'
0003a618  bl       #0xf21c                                 
0003a61c  cmp      r0, #0                                  
0003a620  movne    r6, #0                                  
0003a624  str      r0, [sp, #0xc]                          
0003a628  movne    r5, sb                                  
0003a62c  movne    r7, r6                                  
0003a630  bne      #0x3a6f4                                
0003a634  mov      r0, r4                                  
0003a638  ldr      r1, [pc, #0x1cc]                            ; [0x3a80c] = 0x278893  -> 'config'
0003a63c  bl       #0xf990                                 
