---- VA 0x3aad0..0x3addc (segment va=0x8000 fileoff=0x0 -> file 0x32ad0)
0003aad0  push     {r4, r5, r6, r7, r8, sb, sl, fp, lr}    
0003aad4  sub      sp, sp, #0x194                          
0003aad8  mov      r4, r0                                  
0003aadc  str      r1, [sp, #4]                            
0003aae0  mov      r2, #0x80                               
0003aae4  add      r0, sp, #0x110                          
0003aae8  mov      r1, #0                                  
0003aaec  bl       #0xf600                                 
0003aaf0  ldr      r4, [r4, #0x10]                         
0003aaf4  ldr      r2, [sp, #4]                            
0003aaf8  mov      r6, #0                                  
0003aafc  str      r4, [sp, #8]                            
0003ab00  add      r5, r2, #0x140                          
0003ab04  mov      r4, r6                                  
0003ab08  b        #0x3ad6c                                
0003ab0c  ldr      r3, [r5, #-0x7c]                        
0003ab10  add      r8, sp, #0x110                          
0003ab14  mov      r1, sb                                  
0003ab18  mov      r2, #0x80                               
0003ab1c  mov      r0, r8                                  
0003ab20  ldr      sl, [r5, #-0x80]                        
0003ab24  str      r3, [sp, #0xc]                          
0003ab28  ldr      fp, [r5, #-0x78]                        
0003ab2c  bl       #0x173328                               
0003ab30  mov      r3, #0                                  
0003ab34  mov      r0, r8                                  
0003ab38  strb     r3, [sp, #0x18f]                        
0003ab3c  bl       #0x17399c                               
0003ab40  mov      r1, #0x5c                               
0003ab44  mov      r7, r0                                  
0003ab48  mov      r0, r8                                  
0003ab4c  bl       #0xfa80                                 
0003ab50  cmp      r0, #0                                  
0003ab54  bne      #0x3ab64                                
0003ab58  sub      r7, r7, #1                              
0003ab5c  cmp      r7, #0xff                               
0003ab60  bls      #0x3ab80                                
0003ab64  add      r4, r4, #1                              
0003ab68  mov      r0, #4                                  
0003ab6c  ldr      r1, [pc, #0x228]                            ; [0x3ad9c] = 0x277da4  -> 'SS_NETMAIN_Update_PathFileEx :file = %s failure(count = %d)\\n'
0003ab70  add      r2, sp, #0x110                          
0003ab74  mov      r3, r4                                  
0003ab78  bl       #0x61928                                
0003ab7c  b        #0x3ad64                                
0003ab80  mov      r0, r8                                  
0003ab84  ldr      r1, [pc, #0x214]                            ; [0x3ada0] = 0x26794d  -> 'ix3000-bak'
0003ab88  bl       #0xf990                                 
0003ab8c  cmp      r0, #0                                  
0003ab90  bne      #0x3aba8                                
0003ab94  mov      r0, r8                                  
0003ab98  ldr      r1, [pc, #0x204]                            ; [0x3ada4] = 0x277de1  -> 'S10mpp'
0003ab9c  bl       #0xf990                                 
0003aba0  subs     r7, r0, #0                              
0003aba4  beq      #0x3abbc                                
0003aba8  mov      r0, #4                                  
0003abac  ldr      r1, [pc, #0x1f4]                            ; [0x3ada8] = 0x277de8  -> 'update file skip %s\\n'
0003abb0  add      r2, sp, #0x110                          
0003abb4  bl       #0x61928                                
0003abb8  b        #0x3ad64                                
0003abbc  cmp      fp, #0xa                                
0003abc0  bne      #0x3abd4                                
0003abc4  add      r0, sb, #0x8c                           
0003abc8  mov      r1, r8                                  
0003abcc  bl       #0x39fe4                                
0003abd0  b        #0x3ac08                                
0003abd4  ldr      r2, [sp, #4]                            
0003abd8  ldr      r3, [sp, #0xc]                          
0003abdc  mov      r0, r8                                  
0003abe0  ldr      r1, [pc, #0x1c4]                            ; [0x3adac] = 0x277b39  -> 'ix3000.tar'
0003abe4  add      fp, r2, r3                              
0003abe8  bl       #0xf990                                 
0003abec  subs     sb, r0, #0                              
0003abf0  beq      #0x3ac10                                
0003abf4  mov      r0, r8                                  
0003abf8  mov      r1, fp                                  
0003abfc  mov      r2, sl                                  
0003ac00  mov      r3, r7                                  
0003ac04  bl       #0x3a83c                                
0003ac08  mov      r1, r0                                  
0003ac0c  b        #0x3ad10                                
0003ac10  mov      r0, r8                                  
0003ac14  ldr      r1, [pc, #0x194]                            ; [0x3adb0] = 0x271503  -> 'en.tar'
0003ac18  bl       #0xf990                                 
0003ac1c  subs     r7, r0, #0                              
0003ac20  beq      #0x3ac44                                
0003ac24  mov      r1, fp                                  
0003ac28  mov      r0, r8                                  
0003ac2c  mov      r2, sl                                  
0003ac30  mov      r3, sb                                  
0003ac34  bl       #0x3a994                                
0003ac38  mov      r7, sb                                  
0003ac3c  mov      r1, r0                                  
0003ac40  b        #0x3ad10                                
0003ac44  mov      r0, r8                                  
0003ac48  ldr      r1, [pc, #0x164]                            ; [0x3adb4] = 0x277dfd  -> 'uImage'
0003ac4c  bl       #0xf990                                 
0003ac50  cmp      r0, #0                                  
0003ac54  beq      #0x3ac6c                                
0003ac58  mov      r0, r8                                  
0003ac5c  mov      r1, fp                                  
0003ac60  mov      r2, sl                                  
0003ac64  bl       #0x3a1b0                                
0003ac68  b        #0x3ac08                                
0003ac6c  mov      r0, r8                                  
0003ac70  ldr      r1, [pc, #0x140]                            ; [0x3adb8] = 0x277e04  -> 'rootfs.part'
0003ac74  bl       #0xf990                                 
0003ac78  cmp      r0, #0                                  
0003ac7c  beq      #0x3ac9c                                
0003ac80  mov      r1, fp                                  
0003ac84  mov      r0, r8                                  
0003ac88  mov      r2, sl                                  
0003ac8c  bl       #0x3a010                                
0003ac90  mov      r7, #0                                  
0003ac94  mov      r1, r0                                  
0003ac98  b        #0x3ad10                                
0003ac9c  mov      r0, r8                                  
0003aca0  ldr      r1, [pc, #0x114]                            ; [0x3adbc] = 0x277e15  -> 'run_once.sh'
0003aca4  bl       #0x17375c                               
0003aca8  subs     r7, r0, #0                              
0003acac  bne      #0x3acf8                                
0003acb0  mov      r1, fp                                  
0003acb4  ldr      r0, [pc, #0x104]                            ; [0x3adc0] = 0x277e10  -> '/tmp/run_once.sh'
0003acb8  mov      r2, sl                                  
0003acbc  bl       #0x3a52c                                
0003acc0  subs     r1, r0, #0                              
0003acc4  bne      #0x3ad10                                
0003acc8  add      r7, sp, #0x10                           
0003accc  mov      r0, r7                                  
0003acd0  mov      r2, #0x100                              
0003acd4  bl       #0xf600                                 
0003acd8  ldr      r2, [pc, #0xe0]                             ; [0x3adc0] = 0x277e10  -> '/tmp/run_once.sh'
0003acdc  mov      r0, r7                                  
0003ace0  ldr      r1, [pc, #0xdc]                             ; [0x3adc4] = 0x277e21  -> 'chmod a+x %s;sh %s &'
0003ace4  mov      r3, r2                                  
0003ace8  bl       #0xf7d4                                 
0003acec  mov      r0, r7                                  
0003acf0  bl       #0xeb98                                 
0003acf4  b        #0x3ad5c                                
0003acf8  mov      r1, fp                                  
0003acfc  mov      r0, r8                                  
0003ad00  mov      r2, sl                                  
0003ad04  bl       #0x3a52c                                
0003ad08  mov      r7, #1                                  
0003ad0c  mov      r1, r0                                  
0003ad10  cmp      r1, #0                                  
0003ad14  bge      #0x3ad34                                
0003ad18  add      r4, r4, #1                              
0003ad1c  mov      r0, #3                                  
0003ad20  ldr      r1, [pc, #0xa0]                             ; [0x3adc8] = 0x277e36  -> 'SS_NETMAIN_Update_PathFileEx :%s failure(count = %d)\\n'
0003ad24  add      r2, sp, #0x110                          
0003ad28  mov      r3, r4                                  
0003ad2c  bl       #0x61928                                
0003ad30  b        #0x3ad5c                                
0003ad34  cmp      r7, #0                                  
0003ad38  beq      #0x3ad5c                                
0003ad3c  add      r7, sp, #0x110                          
0003ad40  ldr      r1, [pc, #0x84]                             ; [0x3adcc] = 0x1ff
0003ad44  mov      r0, r7                                  
0003ad48  bl       #0xf258                                 
0003ad4c  mov      r0, #4                                  
0003ad50  ldr      r1, [pc, #0x78]                             ; [0x3add0] = 0x277e6c  -> 'SS_NETMAIN_Update_PathFileEx :%s success\\n'
0003ad54  mov      r2, r7                                  
0003ad58  bl       #0x61928                                
0003ad5c  ldr      r0, [pc, #0x70]                             ; [0x3add4] = 0x2710
0003ad60  bl       #0xebc8                                 
0003ad64  add      r6, r6, #1                              
0003ad68  add      r5, r5, #0x100                          
0003ad6c  ldr      r2, [sp, #8]                            
0003ad70  sub      sb, r5, #0x100                          
0003ad74  cmp      r6, r2                                  
0003ad78  blt      #0x3ab0c                                
0003ad7c  mov      r0, #5                                  
0003ad80  ldr      r1, [pc, #0x50]                             ; [0x3add8] = 0x277e96  -> 'UPDATE PathFileEx DONE!\\n'
0003ad84  bl       #0x61928                                
0003ad88  cmp      r4, #0                                  
0003ad8c  moveq    r0, r4                                  
0003ad90  mvnne    r0, #0                                  
0003ad94  add      sp, sp, #0x194                          
0003ad98  pop      {r4, r5, r6, r7, r8, sb, sl, fp, pc}    
0003ad9c  eoreq    r7, r7, r4, lsr #27                     
0003ada0  eoreq    r7, r6, sp, asr #18                     
0003ada4  eoreq    r7, r7, r1, ror #27                     
0003ada8  eoreq    r7, r7, r8, ror #27                     
0003adac  eoreq    r7, r7, sb, lsr fp                      
0003adb0  eoreq    r1, r7, r3, lsl #10                     
0003adb4  .byte    0xfd, 0x7d, 0x27, 0x00                  
0003adb8  eoreq    r7, r7, r4, lsl #28                     
0003adbc  eoreq    r7, r7, r5, lsl lr                      
0003adc0  eoreq    r7, r7, r0, lsl lr                      
0003adc4  eoreq    r7, r7, r1, lsr #28                     
0003adc8  eoreq    r7, r7, r6, lsr lr                      
0003adcc  strdeq   r0, r1, [r0], -pc                       
0003add0  eoreq    r7, r7, ip, ror #28                     
0003add4  andeq    r2, r0, r0, lsl r7                      
0003add8  mlaeq    r7, r6, lr, r7                          
