---- VA 0x2f650..0x2f8d0 (segment va=0x8000 fileoff=0x0 -> file 0x27650)
0002f650  push     {r4, r5, r6, r7, r8, lr}                
0002f654  sub      sp, sp, #0x120                          
0002f658  add      r6, sp, #0x1c                           
0002f65c  mov      r4, r0                                  
0002f660  mov      r1, #0                                  
0002f664  mov      r2, #0x100                              
0002f668  mov      r0, r6                                  
0002f66c  bl       #0xf600                                 
0002f670  mov      r3, #0                                  
0002f674  ldr      r1, [pc, #0x4a0]                            ; [0x2fb1c] = 0x26822d  -> 'filename'
0002f678  ldr      r2, [pc, #0x4a0]                            ; [0x2fb20] = 0x2a656c
0002f67c  mov      r0, r4                                  
0002f680  str      r3, [sp, #0x11c]                        
0002f684  bl       #0x12e19c                               
0002f688  mov      r5, r0                                  
0002f68c  mov      r0, r4                                  
0002f690  bl       #0x26d10                                
0002f694  cmp      r0, #2                                  
0002f698  bne      #0x2f8dc                                
0002f69c  mov      r0, r4                                  
0002f6a0  bl       #0x2516c                                
0002f6a4  mov      r1, r5                                  
0002f6a8  ldr      r0, [pc, #0x474]                            ; [0x2fb24] = 0x275141  -> 'upgrade_cgi: filename = %s!\\n'
0002f6ac  bl       #0xfb04                                 
0002f6b0  mov      r0, r5                                  
0002f6b4  bl       #0x17399c                               
0002f6b8  cmp      r0, #0                                  
0002f6bc  beq      #0x2fa24                                
0002f6c0  mov      r0, r5                                  
0002f6c4  mov      r1, #0x5c                               
0002f6c8  bl       #0xee50                                 
0002f6cc  cmp      r0, #0                                  
0002f6d0  bne      #0x2f700                                
0002f6d4  mov      r0, r5                                  
0002f6d8  mov      r1, #0x2f                               
0002f6dc  bl       #0xee50                                 
0002f6e0  cmp      r0, #0                                  
0002f6e4  bne      #0x2f700                                
0002f6e8  mov      r3, #0x2f                               
0002f6ec  strb     r3, [sp, #0x1c]                         
0002f6f0  add      r0, r6, #1                              
0002f6f4  mov      r1, r5                                  
0002f6f8  mov      r2, #0xfe                               
0002f6fc  b        #0x2f70c                                
0002f700  add      r0, sp, #0x1c                           
0002f704  mov      r1, r5                                  
0002f708  mov      r2, #0xff                               
0002f70c  bl       #0x634b8                                
0002f710  add      r6, sp, #0x1c                           
0002f714  ldr      r0, [pc, #0x40c]                            ; [0x2fb28] = 0x2737f0  -> '\\n...................Upgrade!...................\\n'
0002f718  bl       #0xfb58                                 
0002f71c  mov      r1, r6                                  
0002f720  ldr      r2, [r4, #0x110]                        
0002f724  ldr      r0, [pc, #0x400]                            ; [0x2fb2c] = 0x268272  -> 'Filename=%s  ....... fileLen:%d\\n'
0002f728  bl       #0xfb04                                 
0002f72c  mov      r0, r6                                  
0002f730  ldr      r1, [pc, #0x3f8]                            ; [0x2fb30] = 0x27515e  -> '.udx'
0002f734  bl       #0xf990                                 
0002f738  cmp      r0, #0                                  
0002f73c  bne      #0x2f754                                
0002f740  mov      r0, r6                                  
0002f744  ldr      r1, [pc, #0x3e8]                            ; [0x2fb34] = 0x275163  -> '.lang'
0002f748  bl       #0xf990                                 
0002f74c  cmp      r0, #0                                  
0002f750  beq      #0x2f75c                                
0002f754  mov      r3, #0x10                               
0002f758  b        #0x2f788                                
0002f75c  mov      r0, r6                                  
0002f760  ldr      r1, [pc, #0x3d0]                            ; [0x2fb38] = 0x275169  -> '.cod'
0002f764  bl       #0xf990                                 
0002f768  cmp      r0, #0                                  
0002f76c  bne      #0x2f784                                
0002f770  mov      r0, r6                                  
0002f774  ldr      r1, [pc, #0x3c0]                            ; [0x2fb3c] = 0x27516e  -> '.ptz'
0002f778  bl       #0xf990                                 
0002f77c  subs     r7, r0, #0                              
0002f780  beq      #0x2f7a8                                
0002f784  mov      r3, #0x11                               
0002f788  str      r3, [sp]                                
0002f78c  add      r3, sp, #0x1c                           
0002f790  str      r3, [sp, #4]                            
0002f794  ldr      r3, [r4, #0xec]                         
0002f798  str      r3, [sp, #8]                            
0002f79c  ldr      r3, [r4, #0x110]                        
0002f7a0  str      r3, [sp, #0xc]                          
0002f7a4  b        #0x2f8b4                                
0002f7a8  mov      r0, r6                                  
0002f7ac  ldr      r1, [pc, #0x38c]                            ; [0x2fb40] = 0x275173  -> '.uoc'
0002f7b0  bl       #0xf990                                 
0002f7b4  subs     r8, r0, #0                              
0002f7b8  movne    r3, #7                                  
0002f7bc  bne      #0x2f81c                                
0002f7c0  mov      r0, r6                                  
0002f7c4  ldr      r1, [pc, #0x378]                            ; [0x2fb44] = 0x27af4f  -> '.xml'
0002f7c8  bl       #0xf990                                 
0002f7cc  subs     r7, r0, #0                              
0002f7d0  beq      #0x2f804                                
0002f7d4  mov      r3, #0x22                               
0002f7d8  str      r3, [sp]                                
0002f7dc  ldr      r3, [r4, #0xec]                         
0002f7e0  str      r6, [sp, #4]                            
0002f7e4  str      r3, [sp, #8]                            
0002f7e8  ldr      r3, [r4, #0x110]                        
0002f7ec  mov      r0, #1                                  
0002f7f0  str      r3, [sp, #0xc]                          
0002f7f4  add      r3, sp, #0x11c                          
0002f7f8  str      r3, [sp, #0x10]                         
0002f7fc  mov      r1, r8                                  
0002f800  b        #0x2f8c4                                
0002f804  mov      r0, r6                                  
0002f808  ldr      r1, [pc, #0x338]                            ; [0x2fb48] = 0x286537  -> '.pem'
0002f80c  bl       #0xf990                                 
0002f810  cmp      r0, #0                                  
0002f814  beq      #0x2f848                                
0002f818  mov      r3, #0x21                               
0002f81c  str      r3, [sp]                                
0002f820  ldr      r3, [r4, #0xec]                         
0002f824  str      r6, [sp, #4]                            
0002f828  str      r3, [sp, #8]                            
0002f82c  ldr      r3, [r4, #0x110]                        
0002f830  mov      r0, #1                                  
0002f834  str      r3, [sp, #0xc]                          
0002f838  add      r3, sp, #0x11c                          
0002f83c  str      r3, [sp, #0x10]                         
0002f840  mov      r1, r7                                  
0002f844  b        #0x2f8c4                                
0002f848  mov      r0, r6                                  
0002f84c  ldr      r1, [pc, #0x2f8]                            ; [0x2fb4c] = 0x27517e  -> '.wav'
0002f850  bl       #0xf990                                 
0002f854  cmp      r0, #0                                  
0002f858  beq      #0x2fb08                                
0002f85c  ldr      r8, [r4, #0x110]                        
0002f860  cmp      r8, #0x32000                            
0002f864  bge      #0x2fb08                                
0002f868  mov      r0, r6                                  
0002f86c  ldr      r1, [pc, #0x2dc]                            ; [0x2fb50] = 0x275178  -> 'bells1.wav'
0002f870  bl       #0xf990                                 
0002f874  cmp      r0, #0                                  
0002f878  bne      #0x2f898                                
0002f87c  add      r7, sp, #0x1c                           
0002f880  mov      r0, r7                                  
0002f884  ldr      r1, [pc, #0x2c8]                            ; [0x2fb54] = 0x275183  -> 'bells2.wav'
0002f888  bl       #0xf990                                 
0002f88c  cmp      r0, #0                                  
0002f890  mvneq    r6, #1                                  
0002f894  beq      #0x2fa48                                
0002f898  mov      r3, #0x23                               
0002f89c  str      r3, [sp]                                
0002f8a0  add      r3, sp, #0x1c                           
0002f8a4  str      r3, [sp, #4]                            
0002f8a8  ldr      r3, [r4, #0xec]                         
0002f8ac  str      r8, [sp, #0xc]                          
0002f8b0  str      r3, [sp, #8]                            
0002f8b4  add      r3, sp, #0x11c                          
0002f8b8  mov      r0, #1                                  
0002f8bc  mov      r1, #0                                  
0002f8c0  str      r3, [sp, #0x10]                         
0002f8c4  mov      r2, r1                                  
0002f8c8  mov      r3, r1                                  
0002f8cc  bl       #0x3addc                                
