---- VA 0x27c7c..0x28258 (segment va=0x8000 fileoff=0x0 -> file 0x1fc7c)
00027c7c  push     {r4, r5, r6, r7, r8, lr}                
00027c80  sub      sp, sp, #0x230                          
00027c84  add      r6, sp, #0x20c                          
00027c88  mov      r1, #0                                  
00027c8c  mov      r4, r0                                  
00027c90  mov      r2, #0x20                               
00027c94  mov      r0, r6                                  
00027c98  bl       #0xf600                                 
00027c9c  mov      r0, r4                                  
00027ca0  bl       #0x26d10                                
00027ca4  cmp      r0, #2                                  
00027ca8  mov      r7, r0                                  
00027cac  movne    r1, #0                                  
00027cb0  bne      #0x281bc                                
00027cb4  mov      r0, r4                                  
00027cb8  add      r5, sp, #0x11c                          
00027cbc  bl       #0x2516c                                
00027cc0  mov      r0, r5                                  
00027cc4  bl       #0x3cf84                                
00027cc8  ldr      r1, [pc, #0x4fc]                            ; [0x281cc] = 0x2a789a  -> 'action'
00027ccc  ldr      r0, [r4, #0xb8]                         
00027cd0  bl       #0x253dc                                
00027cd4  mov      r2, #0x20                               
00027cd8  mov      r1, r0                                  
00027cdc  mov      r0, r6                                  
00027ce0  bl       #0x634b8                                
00027ce4  mov      r0, r6                                  
00027ce8  ldr      r1, [pc, #0x4e0]                            ; [0x281d0] = 0x2caa61  -> 'get'
00027cec  mov      r2, #4                                  
00027cf0  bl       #0xee5c                                 
00027cf4  cmp      r0, #0                                  
00027cf8  bne      #0x27d48                                
00027cfc  ldrb     r2, [sp, #0x120]                        
00027d00  mov      r0, r4                                  
00027d04  ldr      r1, [pc, #0x4c8]                            ; [0x281d4] = 0x27c831  -> 'Type=%d\\n'
00027d08  bl       #0x12d9ac                               
00027d0c  ldrb     r3, [sp, #0x123]                        
00027d10  cmp      r3, #0                                  
00027d14  movne    r2, #1                                  
00027d18  bne      #0x27d28                                
00027d1c  ldrb     r2, [sp, #0x124]                        
00027d20  subs     r2, r2, #0                              
00027d24  movne    r2, #1                                  
00027d28  mov      r0, r4                                  
00027d2c  ldr      r1, [pc, #0x4a4]                            ; [0x281d8] = 0x2736ba  -> 'Certificate=%d\\n'
00027d30  bl       #0x12d9ac                               
00027d34  mov      r0, r4                                  
00027d38  ldr      r1, [pc, #0x49c]                            ; [0x281dc] = 0x2736ca  -> 'Request=%d\\n'
00027d3c  ldrb     r2, [sp, #0x122]                        
00027d40  bl       #0x12d9ac                               
00027d44  b        #0x28084                                
00027d48  mov      r0, r6                                  
00027d4c  ldr      r1, [pc, #0x48c]                            ; [0x281e0] = 0x2b13c6  -> 'set'
00027d50  mov      r2, #4                                  
00027d54  bl       #0xee5c                                 
00027d58  subs     r3, r0, #0                              
00027d5c  bne      #0x27d94                                
00027d60  mov      r0, r4                                  
00027d64  ldr      r1, [pc, #0x478]                            ; [0x281e4] = 0x2af516  -> 'Type'
00027d68  add      r2, sp, #0x22c                          
00027d6c  str      r7, [sp]                                
00027d70  bl       #0x254f4                                
00027d74  cmp      r0, #0                                  
00027d78  blt      #0x281b0                                
00027d7c  ldrne    r3, [sp, #0x22c]                        
00027d80  mov      r1, #0                                  
00027d84  strbne   r3, [sp, #0x120]                        
00027d88  ldrb     r0, [sp, #0x120]                        
00027d8c  bl       #0x3f974                                
00027d90  b        #0x281a8                                
00027d94  ldr      r1, [pc, #0x44c]                            ; [0x281e8] = 0x2736d6  -> 'printreq'
00027d98  mov      r0, r6                                  
00027d9c  mov      r2, #9                                  
00027da0  bl       #0xee5c                                 
00027da4  subs     r1, r0, #0                              
00027da8  bne      #0x27dc8                                
00027dac  ldr      r0, [pc, #0x438]                            ; [0x281ec] = 0x2736df  -> '/usr/privcsrSrv.pem'
00027db0  bl       #0xf0c0                                 
00027db4  cmp      r0, #0                                  
00027db8  moveq    r0, r4                                  
00027dbc  ldreq    r1, [pc, #0x428]                            ; [0x281ec] = 0x2736df  -> '/usr/privcsrSrv.pem'
00027dc0  beq      #0x27df8                                
00027dc4  b        #0x28030                                
00027dc8  ldr      r1, [pc, #0x420]                            ; [0x281f0] = 0x27370b  -> 'printcert'
00027dcc  mov      r0, r6                                  
00027dd0  mov      r2, #0xa                                
00027dd4  bl       #0xee5c                                 
00027dd8  subs     r1, r0, #0                              
00027ddc  bne      #0x27e00                                
00027de0  ldr      r0, [pc, #0x40c]                            ; [0x281f4] = 0x273715  -> '/usr/certSrv.pem'
00027de4  bl       #0xf0c0                                 
00027de8  cmp      r0, #0                                  
00027dec  bne      #0x28078                                
00027df0  ldr      r1, [pc, #0x3fc]                            ; [0x281f4] = 0x273715  -> '/usr/certSrv.pem'
00027df4  mov      r0, r4                                  
00027df8  bl       #0x12da30                               
00027dfc  b        #0x28084                                
00027e00  ldr      r1, [pc, #0x3f0]                            ; [0x281f8] = 0x273736  -> 'createreq'
00027e04  mov      r0, r6                                  
00027e08  mov      r2, #0xa                                
00027e0c  bl       #0xee5c                                 
00027e10  subs     r1, r0, #0                              
00027e14  bne      #0x27eec                                
00027e18  ldr      r0, [pc, #0x3cc]                            ; [0x281ec] = 0x2736df  -> '/usr/privcsrSrv.pem'
00027e1c  bl       #0xf0c0                                 
00027e20  cmp      r0, #0                                  
00027e24  beq      #0x27ee0                                
00027e28  mov      r3, #1                                  
00027e2c  strb     r3, [sp, #0x121]                        
00027e30  ldr      r1, [pc, #0x3c4]                            ; [0x281fc] = 0x273740  -> 'Country'
00027e34  add      r2, r5, #9                              
00027e38  add      r3, r3, #2                              
00027e3c  mov      r0, r4                                  
00027e40  bl       #0x254c4                                
00027e44  ldr      r1, [pc, #0x3b4]                            ; [0x28200] = 0x2abcc9  -> 'State'
00027e48  add      r2, sp, #0x128                          
00027e4c  mov      r3, #0x28                               
00027e50  mov      r0, r4                                  
00027e54  bl       #0x254c4                                
00027e58  ldr      r1, [pc, #0x3a4]                            ; [0x28204] = 0x273748  -> 'Locality'
00027e5c  add      r2, r5, #0x34                           
00027e60  mov      r3, #0x28                               
00027e64  mov      r0, r4                                  
00027e68  bl       #0x254c4                                
00027e6c  ldr      r1, [pc, #0x394]                            ; [0x28208] = 0x273751  -> 'Organization'
00027e70  add      r2, r5, #0x5c                           
00027e74  mov      r3, #0x28                               
00027e78  mov      r0, r4                                  
00027e7c  bl       #0x254c4                                
00027e80  ldr      r1, [pc, #0x384]                            ; [0x2820c] = 0x27375e  -> 'Unit'
00027e84  add      r2, r5, #0x84                           
00027e88  mov      r3, #0x28                               
00027e8c  mov      r0, r4                                  
00027e90  bl       #0x254c4                                
00027e94  ldr      r1, [pc, #0x374]                            ; [0x28210] = 0x273763  -> 'CommonName'
00027e98  add      r2, r5, #0xac                           
00027e9c  mov      r3, #0x40                               
00027ea0  mov      r0, r4                                  
00027ea4  bl       #0x254c4                                
00027ea8  mov      r3, #0x800                              
00027eac  str      r3, [sp]                                
00027eb0  mov      r0, r4                                  
00027eb4  ldr      r1, [pc, #0x358]                            ; [0x28214] = 0x27376e  -> 'KeyLength'
00027eb8  add      r2, sp, #0x22c                          
00027ebc  sub      r3, r3, #0x600                          
00027ec0  bl       #0x254f4                                
00027ec4  cmp      r0, #0                                  
00027ec8  blt      #0x281b0                                
00027ecc  addne    r2, sp, #0x200                          
00027ed0  ldrhne   r2, [r2, #0x2c]                         
00027ed4  addne    r3, sp, #0x200                          
00027ed8  strhne   r2, [r3, #0xa]                          
00027edc  b        #0x27fc8                                
00027ee0  mov      r0, r4                                  
00027ee4  ldr      r1, [pc, #0x32c]                            ; [0x28218] = 0x273778  -> 'Certificate request exists\\n'
00027ee8  b        #0x28080                                
00027eec  mov      r0, r6                                  
00027ef0  ldr      r1, [pc, #0x324]                            ; [0x2821c] = 0x273794  -> 'createcert'
00027ef4  mov      r2, #0xb                                
00027ef8  bl       #0xee5c                                 
00027efc  subs     r8, r0, #0                              
00027f00  bne      #0x27ff0                                
00027f04  ldr      r0, [pc, #0x2e8]                            ; [0x281f4] = 0x273715  -> '/usr/certSrv.pem'
00027f08  mov      r1, r8                                  
00027f0c  bl       #0xf0c0                                 
00027f10  cmp      r0, #0                                  
00027f14  beq      #0x27fe4                                
00027f18  ldr      r1, [pc, #0x2dc]                            ; [0x281fc] = 0x273740  -> 'Country'
00027f1c  add      r2, r5, #9                              
00027f20  mov      r3, #3                                  
00027f24  mov      r0, r4                                  
00027f28  strb     r8, [sp, #0x121]                        
00027f2c  bl       #0x254c4                                
00027f30  ldr      r1, [pc, #0x2c8]                            ; [0x28200] = 0x2abcc9  -> 'State'
00027f34  add      r2, sp, #0x128                          
00027f38  mov      r3, #0x28                               
00027f3c  mov      r0, r4                                  
00027f40  bl       #0x254c4                                
00027f44  ldr      r1, [pc, #0x2b8]                            ; [0x28204] = 0x273748  -> 'Locality'
00027f48  add      r2, r5, #0x34                           
00027f4c  mov      r3, #0x28                               
00027f50  mov      r0, r4                                  
00027f54  bl       #0x254c4                                
00027f58  ldr      r1, [pc, #0x2a8]                            ; [0x28208] = 0x273751  -> 'Organization'
00027f5c  add      r2, r5, #0x5c                           
00027f60  mov      r3, #0x28                               
00027f64  mov      r0, r4                                  
00027f68  bl       #0x254c4                                
00027f6c  ldr      r1, [pc, #0x298]                            ; [0x2820c] = 0x27375e  -> 'Unit'
00027f70  add      r2, r5, #0x84                           
00027f74  mov      r3, #0x28                               
00027f78  mov      r0, r4                                  
00027f7c  bl       #0x254c4                                
00027f80  ldr      r1, [pc, #0x288]                            ; [0x28210] = 0x273763  -> 'CommonName'
00027f84  add      r2, r5, #0xac                           
00027f88  mov      r3, #0x40                               
00027f8c  mov      r0, r4                                  
00027f90  bl       #0x254c4                                
00027f94  ldr      r3, [pc, #0x284]                            ; [0x28220] = 0xffff
00027f98  mov      r0, r4                                  
00027f9c  str      r3, [sp]                                
00027fa0  ldr      r1, [pc, #0x27c]                            ; [0x28224] = 0x27379f  -> 'Days'
00027fa4  add      r2, sp, #0x22c                          
00027fa8  mov      r3, #1                                  
00027fac  bl       #0x254f4                                
00027fb0  cmp      r0, #0                                  
00027fb4  blt      #0x281b0                                
00027fb8  addne    r3, sp, #0x200                          
00027fbc  ldrhne   r3, [r3, #0x2c]                         
00027fc0  addne    r2, sp, #0x200                          
00027fc4  strhne   r3, [r2, #8]                            
00027fc8  add      r5, sp, #0x11c                          
00027fcc  mov      r0, r5                                  
00027fd0  bl       #0x25470                                
00027fd4  cmp      r0, #0                                  
00027fd8  movne    r0, r5                                  
00027fdc  beq      #0x281b0                                
00027fe0  b        #0x28070                                
00027fe4  mov      r0, r4                                  
00027fe8  ldr      r1, [pc, #0x238]                            ; [0x28228] = 0x2737a4  -> 'Certificate exists\\n'
00027fec  b        #0x28080                                
00027ff0  ldr      r1, [pc, #0x234]                            ; [0x2822c] = 0x2737b8  -> 'deletereq'
00027ff4  mov      r0, r6                                  
00027ff8  mov      r2, #0xa                                
00027ffc  bl       #0xee5c                                 
00028000  subs     r1, r0, #0                              
00028004  bne      #0x2803c                                
00028008  ldr      r0, [pc, #0x1dc]                            ; [0x281ec] = 0x2736df  -> '/usr/privcsrSrv.pem'
0002800c  bl       #0xf0c0                                 
00028010  cmp      r0, #0                                  
00028014  bne      #0x28030                                
00028018  mov      r3, #0xa                                
0002801c  mov      r0, r5                                  
00028020  strb     r3, [sp, #0x121]                        
00028024  bl       #0x3fa0c                                
00028028  mov      r1, r7                                  
0002802c  b        #0x281bc                                
00028030  mov      r0, r4                                  
00028034  ldr      r1, [pc, #0x1f4]                            ; [0x28230] = 0x2736f3  -> 'No certificate request\\n'
00028038  b        #0x28080                                
0002803c  ldr      r1, [pc, #0x1f0]                            ; [0x28234] = 0x2737c2  -> 'deletecert'
00028040  mov      r0, r6                                  
00028044  mov      r2, #0xb                                
00028048  bl       #0xee5c                                 
0002804c  subs     r1, r0, #0                              
00028050  bne      #0x2808c                                
00028054  ldr      r0, [pc, #0x198]                            ; [0x281f4] = 0x273715  -> '/usr/certSrv.pem'
00028058  bl       #0xf0c0                                 
0002805c  cmp      r0, #0                                  
00028060  bne      #0x28078                                
00028064  mov      r3, #0xb                                
00028068  add      r0, sp, #0x11c                          
0002806c  strb     r3, [sp, #0x121]                        
00028070  bl       #0x3fa0c                                
00028074  b        #0x281b8                                
00028078  ldr      r1, [pc, #0x1b8]                            ; [0x28238] = 0x273726  -> 'No certificate\\n'
0002807c  mov      r0, r4                                  
00028080  bl       #0x12d9ac                               
00028084  mov      r1, #1                                  
00028088  b        #0x281bc                                
0002808c  mov      r0, r6                                  
00028090  ldr      r1, [pc, #0x1a4]                            ; [0x2823c] = 0x2737cd  -> 'install'
00028094  mov      r2, #8                                  
00028098  bl       #0xee5c                                 
0002809c  cmp      r0, #0                                  
000280a0  bne      #0x281b0                                
000280a4  add      r5, sp, #0x1c                           
000280a8  mov      r1, #0                                  
000280ac  mov      r2, #0x100                              
000280b0  mov      r0, r5                                  
000280b4  bl       #0xf600                                 
000280b8  mov      r3, #0                                  
000280bc  ldr      r2, [pc, #0x17c]                            ; [0x28240] = 0x2a656c
000280c0  ldr      r1, [pc, #0x17c]                            ; [0x28244] = 0x26822d  -> 'filename'
000280c4  mov      r0, r4                                  
000280c8  str      r3, [sp, #0x22c]                        
000280cc  bl       #0x12e19c                               
000280d0  mov      r6, r0                                  
000280d4  mov      r1, r6                                  
000280d8  ldr      r0, [pc, #0x168]                            ; [0x28248] = 0x2737d5  -> 'https_cgi: filename = %s!\\n'
000280dc  bl       #0xfb04                                 
000280e0  mov      r0, r6                                  
000280e4  bl       #0x17399c                               
000280e8  cmp      r0, #0                                  
000280ec  beq      #0x281b0                                
000280f0  mov      r0, r6                                  
000280f4  ldr      r1, [pc, #0x150]                            ; [0x2824c] = 0x286537  -> '.pem'
000280f8  bl       #0xf990                                 
000280fc  cmp      r0, #0                                  
00028100  beq      #0x281b0                                
00028104  mov      r0, r6                                  
00028108  mov      r1, #0x5c                               
0002810c  bl       #0xee50                                 
00028110  cmp      r0, #0                                  
00028114  bne      #0x28144                                
00028118  mov      r0, r6                                  
0002811c  mov      r1, #0x2f                               
00028120  bl       #0xee50                                 
00028124  cmp      r0, #0                                  
00028128  bne      #0x28144                                
0002812c  mov      r3, #0x2f                               
00028130  strb     r3, [sp, #0x1c]                         
00028134  add      r0, r5, #1                              
00028138  mov      r1, r6                                  
0002813c  mov      r2, #0xfe                               
00028140  b        #0x28150                                
00028144  add      r0, sp, #0x1c                           
00028148  mov      r1, r6                                  
0002814c  mov      r2, #0xff                               
00028150  bl       #0x634b8                                
00028154  add      r5, sp, #0x1c                           
00028158  ldr      r0, [pc, #0xf0]                             ; [0x28250] = 0x2737f0  -> '\\n...................Upgrade!...................\\n'
0002815c  bl       #0xfb58                                 
00028160  mov      r1, r5                                  
00028164  ldr      r2, [r4, #0x110]                        
00028168  ldr      r0, [pc, #0xe4]                             ; [0x28254] = 0x268272  -> 'Filename=%s  ....... fileLen:%d\\n'
0002816c  bl       #0xfb04                                 
00028170  mov      r3, #0x21                               
00028174  str      r3, [sp]                                
00028178  ldr      r3, [r4, #0xec]                         
0002817c  mov      r1, #0                                  
00028180  str      r3, [sp, #8]                            
00028184  ldr      r3, [r4, #0x110]                        
00028188  mov      r0, #1                                  
0002818c  str      r3, [sp, #0xc]                          
00028190  add      r3, sp, #0x22c                          
00028194  str      r3, [sp, #0x10]                         
00028198  mov      r2, r1                                  
0002819c  mov      r3, r1                                  
000281a0  str      r5, [sp, #4]                            
000281a4  bl       #0x3addc                                
000281a8  cmp      r0, #0                                  
000281ac  beq      #0x281b8                                
000281b0  mvn      r1, #0                                  
000281b4  b        #0x281bc                                
000281b8  mov      r1, #2                                  
000281bc  mov      r0, r4                                  
000281c0  bl       #0x25b78                                
000281c4  add      sp, sp, #0x230                          
000281c8  pop      {r4, r5, r6, r7, r8, pc}                
000281cc  mlaeq    sl, sl, r8, r7                          
000281d0  eoreq    sl, ip, r1, ror #20                     
000281d4  eoreq    ip, r7, r1, lsr r8                      
000281d8  .byte    0xba, 0x36, 0x27, 0x00                  
000281dc  eoreq    r3, r7, sl, asr #13                     
000281e0  eoreq    r1, fp, r6, asr #7                      
000281e4  eoreq    pc, sl, r6, lsl r5                      
000281e8  .byte    0xd6, 0x36, 0x27, 0x00                  
000281ec  .byte    0xdf, 0x36, 0x27, 0x00                  
000281f0  eoreq    r3, r7, fp, lsl #14                     
000281f4  eoreq    r3, r7, r5, lsl r7                      
000281f8  eoreq    r3, r7, r6, lsr r7                      
000281fc  eoreq    r3, r7, r0, asr #14                     
00028200  eoreq    fp, sl, sb, asr #25                     
00028204  eoreq    r3, r7, r8, asr #14                     
00028208  eoreq    r3, r7, r1, asr r7                      
0002820c  eoreq    r3, r7, lr, asr r7                      
00028210  eoreq    r3, r7, r3, ror #14                     
00028214  eoreq    r3, r7, lr, ror #14                     
00028218  eoreq    r3, r7, r8, ror r7                      
0002821c  mlaeq    r7, r4, r7, r3                          
00028220  .byte    0xff, 0xff, 0x00, 0x00                  
00028224  mlaeq    r7, pc, r7, r3                          
00028228  eoreq    r3, r7, r4, lsr #15                     
0002822c  .byte    0xb8, 0x37, 0x27, 0x00                  
00028230  .byte    0xf3, 0x36, 0x27, 0x00                  
00028234  eoreq    r3, r7, r2, asr #15                     
00028238  eoreq    r3, r7, r6, lsr #14                     
0002823c  eoreq    r3, r7, sp, asr #15                     
00028240  eoreq    r6, sl, ip, ror #10                     
00028244  eoreq    r8, r6, sp, lsr #4                      
00028248  .byte    0xd5, 0x37, 0x27, 0x00                  
0002824c  eoreq    r6, r8, r7, lsr r5                      
00028250  .byte    0xf0, 0x37, 0x27, 0x00                  
00028254  eoreq    r8, r6, r2, ror r2                      
