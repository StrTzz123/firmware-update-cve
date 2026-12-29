---- VA 0x5c270..0x5c3a0 (segment va=0x8000 fileoff=0x0 -> file 0x54270)
0005c270  cmp      r2, #0x280000                           
0005c274  push     {r4, r5, r6, r7, lr}                    
0005c278  mov      r3, r0                                  
0005c27c  sub      sp, sp, #0x34                           
0005c280  mov      r6, r1                                  
0005c284  mov      r5, r2                                  
0005c288  strhi    r2, [sp]                                
0005c28c  movhi    r0, #3                                  
0005c290  ldrhi    r1, [pc, #0x148]                            ; [0x5c3e0] = 0x27e891  -> '%s: file %s size %d too long!\\n'
0005c294  ldrhi    r2, [pc, #0x148]                            ; [0x5c3e4] = 0x27eacc  -> 'SS_MTD_WriteLinuxKernel'
0005c298  bhi      #0x5c2d4                                
0005c29c  ldr      r0, [pc, #0x144]                            ; [0x5c3e8] = 0x27ea0c  -> '/dev/mtd0'
0005c2a0  mov      r1, #2                                  
0005c2a4  bl       #0xeb50                                 
0005c2a8  subs     r4, r0, #0                              
0005c2ac  bge      #0x5c2e0                                
0005c2b0  bl       #0xeb20                                 
0005c2b4  ldr      r4, [r0]                                
0005c2b8  mov      r0, r4                                  
0005c2bc  bl       #0xfac8                                 
0005c2c0  ldr      r1, [pc, #0x124]                            ; [0x5c3ec] = 0x27e8e9  -> '%s: unable to open mtd device, error %d %s\\n'
0005c2c4  ldr      r2, [pc, #0x118]                            ; [0x5c3e4] = 0x27eacc  -> 'SS_MTD_WriteLinuxKernel'
0005c2c8  mov      r3, r4                                  
0005c2cc  str      r0, [sp]                                
0005c2d0  mov      r0, #3                                  
0005c2d4  bl       #0x61928                                
0005c2d8  mvn      r0, #0                                  
0005c2dc  b        #0x5c3d8                                
0005c2e0  ldr      r1, [pc, #0x108]                            ; [0x5c3f0] = 0x80204d01
0005c2e4  add      r2, sp, #8                              
0005c2e8  bl       #0xeec8                                 
0005c2ec  ldr      r3, [sp, #0x14]                         
0005c2f0  ldrb     r1, [sp, #8]                            
0005c2f4  ldr      r2, [sp, #0x10]                         
0005c2f8  ldr      r0, [pc, #0xf4]                             ; [0x5c3f4] = 0x27e915  -> 'MTD Type: %x\\nMTD total size: %x bytes\\nMTD erase size: %x bytes\\n'
0005c2fc  bl       #0xfb04                                 
0005c300  ldr      r0, [pc, #0xf0]                             ; [0x5c3f8] = 0x27ea16  -> 'Erasing linux kernel started...'
0005c304  bl       #0xfb58                                 
0005c308  ldr      r3, [sp, #0x14]                         
0005c30c  str      r3, [sp, #0x2c]                         
0005c310  mov      r3, #0x80000                            
0005c314  b        #0x5c348                                
0005c318  add      r7, sp, #0x28                           
0005c31c  ldr      r1, [pc, #0xd8]                             ; [0x5c3fc] = 0x40084d06
0005c320  mov      r2, r7                                  
0005c324  mov      r0, r4                                  
0005c328  bl       #0xeec8                                 
0005c32c  mov      r2, r7                                  
0005c330  mov      r0, r4                                  
0005c334  ldr      r1, [pc, #0xc4]                             ; [0x5c400] = 0x40084d02
0005c338  bl       #0xeec8                                 
0005c33c  ldr      r3, [sp, #0x2c]                         
0005c340  ldr      r2, [sp, #0x28]                         
0005c344  add      r3, r2, r3                              
0005c348  str      r3, [sp, #0x28]                         
0005c34c  ldr      r3, [sp, #0x28]                         
0005c350  cmp      r3, #0x300000                           
0005c354  blo      #0x5c318                                
0005c358  ldr      r0, [pc, #0xa4]                             ; [0x5c404] = 0x27ea36  -> 'Erasing linux kernel done!'
0005c35c  bl       #0xfb58                                 
0005c360  ldr      r0, [pc, #0xa0]                             ; [0x5c408] = 0x27ea51  -> 'Writing linux kernel started...'
0005c364  bl       #0xfb58                                 
0005c368  mov      r1, #0x80000                            
0005c36c  mov      r2, #0                                  
0005c370  mov      r0, r4                                  
0005c374  bl       #0xefb8                                 
0005c378  mov      r0, r4                                  
0005c37c  mov      r1, r6                                  
0005c380  mov      r2, r5                                  
0005c384  bl       #0xf2dc                                 
0005c388  cmp      r0, r5                                  
0005c38c  beq      #0x5c3c4                                
0005c390  bl       #0xeb20                                 
0005c394  ldr      r5, [r0]                                
0005c398  mov      r0, r5                                  
0005c39c  bl       #0xfac8                                 
