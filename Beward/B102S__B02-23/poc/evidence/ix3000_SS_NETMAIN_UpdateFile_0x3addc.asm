---- VA 0x3addc..0x3b180 (segment va=0x8000 fileoff=0x0 -> file 0x32ddc)
0003addc  push     {r4, r5, r6, r7, r8, sb, sl, fp, lr}    
0003ade0  sub      sp, sp, #0xdc                           
0003ade4  mov      sb, r3                                  
0003ade8  mov      r7, r0                                  
0003adec  mov      fp, r2                                  
0003adf0  str      r1, [sp, #0x14]                         
0003adf4  ldr      r8, [sp, #0x100]                        
0003adf8  ldr      r6, [sp, #0x104]                        
0003adfc  ldr      r5, [sp, #0x10c]                        
0003ae00  ldr      r4, [sp, #0x108]                        
0003ae04  bl       #0x6286c                                
0003ae08  mov      r1, #0                                  
0003ae0c  mov      r2, #0x80                               
0003ae10  mov      sl, r0                                  
0003ae14  add      r0, sp, #0x18                           
0003ae18  bl       #0xf600                                 
0003ae1c  mov      r0, #5                                  
0003ae20  ldr      r1, [pc, #0x320]                            ; [0x3b148] = 0x277eaf  -> 'UpdateFileFun :(%d) ip:%x, port:%x, type:%d, name:%s, len:%d\\n'
0003ae24  mov      r2, r7                                  
0003ae28  mov      r3, fp                                  
0003ae2c  str      sb, [sp]                                
0003ae30  str      r8, [sp, #4]                            
0003ae34  str      r6, [sp, #8]                            
0003ae38  str      r5, [sp, #0xc]                          
0003ae3c  bl       #0x61928                                
0003ae40  cmp      r7, #0                                  
0003ae44  beq      #0x3b13c                                
0003ae48  cmp      r7, #1                                  
0003ae4c  bne      #0x3b0f0                                
0003ae50  bl       #0x626d4                                
0003ae54  cmp      r0, #0                                  
0003ae58  movne    r0, #3                                  
0003ae5c  ldrne    r1, [pc, #0x2e8]                            ; [0x3b14c] = 0x277eed  -> 'SS_NETMAIN_UpdateFile: unable to update file %s, already update in pro'
0003ae60  bne      #0x3ae78                                
0003ae64  bl       #0x6269c                                
0003ae68  subs     sb, r0, #0                              
0003ae6c  beq      #0x3ae88                                
0003ae70  ldr      r1, [pc, #0x2d8]                            ; [0x3b150] = 0x277f3a  -> 'SS_NETMAIN_UpdateFile: unable to update file %s, reboot is requested!\\n'
0003ae74  mov      r0, #3                                  
0003ae78  mov      r2, r6                                  
0003ae7c  bl       #0x61928                                
0003ae80  mvn      r7, #0xdb                               
0003ae84  b        #0x3b13c                                
0003ae88  mov      r0, r7                                  
0003ae8c  bl       #0x626c0                                
0003ae90  mov      r7, sb                                  
0003ae94  b        #0x3aea4                                
0003ae98  mov      r0, r7                                  
0003ae9c  bl       #0x5e994                                
0003aea0  add      r7, r7, #1                              
0003aea4  ldr      r3, [pc, #0x2a8]                            ; [0x3b154] = 0x42a858
0003aea8  ldr      r3, [r3, #0x44]                         
0003aeac  cmp      r7, r3                                  
0003aeb0  blo      #0x3ae98                                
0003aeb4  mov      r0, r6                                  
0003aeb8  mov      r1, #0x5c                               
0003aebc  bl       #0xee50                                 
0003aec0  cmp      r0, #0                                  
0003aec4  bne      #0x3aee0                                
0003aec8  mov      r0, r6                                  
0003aecc  mov      r1, #0x2f                               
0003aed0  bl       #0xee50                                 
0003aed4  cmp      r0, #0                                  
0003aed8  moveq    r7, r6                                  
0003aedc  beq      #0x3aee4                                
0003aee0  add      r7, r0, #1                              
0003aee4  ldr      r3, [pc, #0x26c]                            ; [0x3b158] = 0x375884
0003aee8  ldr      r2, [sp, #0x14]                         
0003aeec  str      r2, [r3]                                
0003aef0  sub      r3, r8, #0x11                           
0003aef4  cmp      r3, #0xf                                
0003aef8  bhi      #0x3af38                                
0003aefc  cmp      r3, #3                                  
0003af00  ldrls    r2, [pc, #0x254]                            ; [0x3b15c] = 0x278164
0003af04  mvnhi    r0, #0                                  
0003af08  ldrls    r0, [r2, r3, lsl #2]                    
0003af0c  mvn      r6, r0                                  
0003af10  lsr      r6, r6, #0x1f                           
0003af14  cmp      r5, #0x17c0                             
0003af18  movgt    r6, #0                                  
0003af1c  cmp      r6, #0                                  
0003af20  beq      #0x3b0e8                                
0003af24  mov      r1, r7                                  
0003af28  mov      r2, r4                                  
0003af2c  mov      r3, r5                                  
0003af30  bl       #0x3a464                                
0003af34  b        #0x3af84                                
0003af38  cmp      r8, #0x21                               
0003af3c  bne      #0x3af50                                
0003af40  mov      r0, r4                                  
0003af44  mov      r1, r5                                  
0003af48  bl       #0x79084                                
0003af4c  b        #0x3af84                                
0003af50  cmp      r8, #0x22                               
0003af54  bne      #0x3af68                                
0003af58  mov      r0, r4                                  
0003af5c  mov      r1, r5                                  
0003af60  bl       #0x39f58                                
0003af64  b        #0x3af84                                
0003af68  cmp      r8, #0x23                               
0003af6c  bne      #0x3af90                                
0003af70  mov      r0, r6                                  
0003af74  mov      r1, r4                                  
0003af78  mov      r2, r5                                  
0003af7c  mov      r3, #0                                  
0003af80  bl       #0x63f70                                
0003af84  mov      r7, r0                                  
0003af88  mov      r6, #0                                  
0003af8c  b        #0x3b0f8                                
0003af90  cmp      r8, #0x10                               
0003af94  bne      #0x3b0f0                                
0003af98  cmp      r5, #0x40                               
0003af9c  bhi      #0x3afb8                                
0003afa0  mov      r2, r6                                  
0003afa4  mov      r0, #3                                  
0003afa8  ldr      r1, [pc, #0x1b0]                            ; [0x3b160] = 0x277f81  -> 'SS_NETMAIN_UpdateFile: file %s is too short!\\n'
0003afac  bl       #0x61928                                
0003afb0  mov      r6, #0                                  
0003afb4  b        #0x3b0e8                                
0003afb8  add      r8, sp, #0x18                           
0003afbc  mov      r2, #0x80                               
0003afc0  add      r1, r4, #0x40                           
0003afc4  mov      r0, r8                                  
0003afc8  ldrb     r6, [r4, #0x18]                         
0003afcc  bl       #0x173328                               
0003afd0  ldr      r1, [pc, #0x18c]                            ; [0x3b164] = 0x271503  -> 'en.tar'
0003afd4  mov      r0, r8                                  
0003afd8  bl       #0xf990                                 
0003afdc  ldr      r1, [pc, #0x184]                            ; [0x3b168] = 0x275163  -> '.lang'
0003afe0  cmp      r0, #0                                  
0003afe4  strne    sl, [r4, #0xc]                          
0003afe8  mov      r0, r7                                  
0003afec  bl       #0xf990                                 
0003aff0  cmp      r0, #0                                  
0003aff4  beq      #0x3b014                                
0003aff8  ldrb     r3, [r4, #0x1b]                         
0003affc  cmp      r3, #1                                  
0003b000  movne    r0, #3                                  
0003b004  ldrne    r1, [pc, #0x160]                            ; [0x3b16c] = 0x277faf  -> 'SS_NETMAIN_UpdateFile: error = not lang file\\n'
0003b008  bne      #0x3b09c                                
0003b00c  mov      r6, #0                                  
0003b010  str      sl, [r4, #0xc]                          
0003b014  sub      r1, r5, #0x40                           
0003b018  mov      r2, #0x40                               
0003b01c  add      r0, sp, #0x98                           
0003b020  add      r1, r4, r1                              
0003b024  bl       #0x173328                               
0003b028  ldr      r2, [sp, #0x98]                         
0003b02c  ldr      r3, [pc, #0x13c]                            ; [0x3b170] = 0x12345678
0003b030  cmp      r2, r3                                  
0003b034  bne      #0x3b044                                
0003b038  ldr      r3, [sp, #0xd4]                         
0003b03c  cmp      r3, r2                                  
0003b040  beq      #0x3b058                                
0003b044  mov      r0, #3                                  
0003b048  ldr      r1, [pc, #0x124]                            ; [0x3b174] = 0x277fdd  -> 'SS_NETMAIN_UpdateFile erry = %x %x\\n'
0003b04c  ldr      r3, [sp, #0xd4]                         
0003b050  bl       #0x61928                                
0003b054  b        #0x3b0e8                                
0003b058  ldr      r2, [r4]                                
0003b05c  cmp      r2, r3                                  
0003b060  bne      #0x3b0c8                                
0003b064  ldr      r3, [r4, #0x3c]                         
0003b068  cmp      r3, r2                                  
0003b06c  bne      #0x3b0c8                                
0003b070  ldr      r3, [r4, #0xc]                          
0003b074  tst      sl, r3                                  
0003b078  beq      #0x3b0c8                                
0003b07c  ldr      r3, [r4, #8]                            
0003b080  tst      r3, #3                                  
0003b084  beq      #0x3b0c8                                
0003b088  ldr      r3, [r4, #0x14]                         
0003b08c  cmp      r5, r3                                  
0003b090  beq      #0x3b0a4                                
0003b094  ldr      r1, [pc, #0xdc]                             ; [0x3b178] = 0x278001  -> 'file length not match .........\\n'
0003b098  mov      r0, #3                                  
0003b09c  bl       #0x61928                                
0003b0a0  b        #0x3b0e8                                
0003b0a4  mov      r0, #5                                  
0003b0a8  ldr      r1, [pc, #0xcc]                             ; [0x3b17c] = 0x278022  -> 'Ready SS_NETMAIN_Update_PathFileEx\\n'
0003b0ac  bl       #0x61928                                
0003b0b0  mov      r0, r4                                  
0003b0b4  mov      r1, r4                                  
0003b0b8  mov      r2, r5                                  
0003b0bc  bl       #0x3aad0                                
0003b0c0  mov      r7, r0                                  
0003b0c4  b        #0x3b0f8                                
0003b0c8  ldr      r3, [r4, #0xc]                          
0003b0cc  mov      r0, #3                                  
0003b0d0  str      r3, [sp]                                
0003b0d4  ldr      r3, [r4, #8]                            
0003b0d8  ldr      r1, [pc, #0xa0]                             ; [0x3b180] = 0x278046  -> 'SS_NETMAIN_UpdateFile errx = %x %x %x %x\\n'
0003b0dc  str      r3, [sp, #4]                            
0003b0e0  ldr      r3, [r4, #0x3c]                         
0003b0e4  bl       #0x61928                                
0003b0e8  mvn      r7, #0                                  
0003b0ec  b        #0x3b0f8                                
0003b0f0  mov      r6, #0                                  
0003b0f4  mov      r7, r6                                  
0003b0f8  ldr      r3, [sp, #0x110]                        
0003b0fc  mov      r0, #0                                  
0003b100  cmp      r3, #0                                  
0003b104  strne    r6, [r3]                                
0003b108  ldr      r3, [pc, #0x48]                             ; [0x3b158] = 0x375884
0003b10c  str      r0, [r3]                                
0003b110  bl       #0x626c0                                
0003b114  cmp      r6, #0                                  
0003b118  beq      #0x3b12c                                
0003b11c  b        #0x3b13c                                
0003b120  mov      r0, r6                                  
0003b124  bl       #0x5e968                                
0003b128  add      r6, r6, #1                              
0003b12c  ldr      r3, [pc, #0x20]                             ; [0x3b154] = 0x42a858
0003b130  ldr      r3, [r3, #0x44]                         
0003b134  cmp      r6, r3                                  
0003b138  blo      #0x3b120                                
0003b13c  mov      r0, r7                                  
0003b140  add      sp, sp, #0xdc                           
0003b144  pop      {r4, r5, r6, r7, r8, sb, sl, fp, pc}    
0003b148  eoreq    r7, r7, pc, lsr #29                     
0003b14c  eoreq    r7, r7, sp, ror #29                     
0003b150  eoreq    r7, r7, sl, lsr pc                      
0003b154  subeq    sl, r2, r8, asr r8                      
0003b158  eorseq   r5, r7, r4, lsl #17                     
0003b15c  eoreq    r8, r7, r4, ror #2                      
0003b160  eoreq    r7, r7, r1, lsl #31                     
0003b164  eoreq    r1, r7, r3, lsl #10                     
0003b168  eoreq    r5, r7, r3, ror #2                      
0003b16c  eoreq    r7, r7, pc, lsr #31                     
0003b170  eorsne   r5, r4, #120, #12                       
0003b174  .byte    0xdd, 0x7f, 0x27, 0x00                  
0003b178  eoreq    r8, r7, r1                              
0003b17c  eoreq    r8, r7, r2, lsr #32                     
