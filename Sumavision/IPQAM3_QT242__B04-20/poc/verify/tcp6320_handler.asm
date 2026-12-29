2018f5a4  e92d4f80  push     {r7, r8, sb, sl, fp, lr}                 
2018f5a8  e24dd040  sub      sp, sp, #0x40                            
2018f5ac  e3a0b000  mov      fp, #0                                   
2018f5b0  e3a09000  mov      sb, #0                                   
2018f5b4  e3a07000  mov      r7, #0                                   
2018f5b8  e59f2488  ldr      r2, [pc, #0x488]                         ; [0x2018fa48]=0x2025c628
2018f5bc  e59f3488  ldr      r3, [pc, #0x488]                         ; [0x2018fa4c]=0x2025c730
2018f5c0  e1a0000d  mov      r0, sp                                   
2018f5c4  e59f1484  ldr      r1, [pc, #0x484]                         ; [0x2018fa50]=0x2025a380 "%s%s"
2018f5c8  eb01c91a  bl       #0x20201a38                              
2018f5cc  e1a0000d  mov      r0, sp                                   
2018f5d0  e59f147c  ldr      r1, [pc, #0x47c]                         ; [0x2018fa54]=0x2025a385 "rb"
2018f5d4  eb01ac55  bl       #0x201fa730                              
2018f5d8  e1a09000  mov      sb, r0                                   
2018f5dc  e3590000  cmp      sb, #0                                   
2018f5e0  1a000004  bne      #0x2018f5f8                              
2018f5e4  e59f046c  ldr      r0, [pc, #0x46c]                         ; [0x2018fa58]=0x2025a388
2018f5e8  e1a0100d  mov      r1, sp                                   
2018f5ec  eb01c9e7  bl       #0x20201d90                              
2018f5f0  e3e00000  mvn      r0, #0                                   
2018f5f4  ea000051  b        #0x2018f740                              
2018f5f8  e1a00009  mov      r0, sb                                   
2018f5fc  e3a01000  mov      r1, #0                                   
2018f600  e3a02002  mov      r2, #2                                   
2018f604  eb01adbd  bl       #0x201fad00                              
2018f608  e1a00009  mov      r0, sb                                   
2018f60c  eb01aea7  bl       #0x201fb0b0                              
2018f610  e59fc444  ldr      ip, [pc, #0x444]                         ; [0x2018fa5c]=0x202923e4
2018f614  e58c0000  str      r0, [ip]                                 
2018f618  e59f343c  ldr      r3, [pc, #0x43c]                         ; [0x2018fa5c]=0x202923e4
2018f61c  e5933000  ldr      r3, [r3]                                 
2018f620  e3530000  cmp      r3, #0                                   
2018f624  ca000003  bgt      #0x2018f638                              
2018f628  e1a00009  mov      r0, sb                                   
2018f62c  eb01aa7d  bl       #0x201fa028                              
2018f630  e3e00000  mvn      r0, #0                                   
2018f634  ea000041  b        #0x2018f740                              
2018f638  e1a00009  mov      r0, sb                                   
2018f63c  eb01b1da  bl       #0x201fbdac                              
2018f640  e59f03b0  ldr      r0, [pc, #0x3b0]                         ; [0x2018f9f8]=0x2029a6f0
2018f644  e59f1410  ldr      r1, [pc, #0x410]                         ; [0x2018fa5c]=0x202923e4
2018f648  e5911000  ldr      r1, [r1]                                 
2018f64c  e3a02001  mov      r2, #1                                   
2018f650  e1a03009  mov      r3, sb                                   
2018f654  eb01acc4  bl       #0x201fa96c                              
2018f658  e1a0b000  mov      fp, r0                                   
2018f65c  e35b0000  cmp      fp, #0                                   
2018f660  aa000003  bge      #0x2018f674                              
2018f664  e1a00009  mov      r0, sb                                   
2018f668  eb01aa6e  bl       #0x201fa028                              
2018f66c  e3e00000  mvn      r0, #0                                   
2018f670  ea000032  b        #0x2018f740                              
2018f674  e1a00009  mov      r0, sb                                   
2018f678  eb01aa6a  bl       #0x201fa028                              
2018f67c  e59f03dc  ldr      r0, [pc, #0x3dc]                         ; [0x2018fa60]=0x2025a3a3
2018f680  eb01c9c2  bl       #0x20201d90                              
2018f684  e3a0a000  mov      sl, #0                                   
2018f688  e35a0007  cmp      sl, #7                                   
2018f68c  aa00000d  bge      #0x2018f6c8                              
2018f690  e59fc374  ldr      ip, [pc, #0x374]                         ; [0x2018fa0c]=0x10020000
2018f694  e08c088a  add      r0, ip, sl, lsl #17                      
2018f698  ebfff6b3  bl       #0x2018d16c                              
2018f69c  e3700001  cmn      r0, #1                                   
2018f6a0  1a000004  bne      #0x2018f6b8                              
2018f6a4  e59f03b8  ldr      r0, [pc, #0x3b8]                         ; [0x2018fa64]=0x2025a3d8
2018f6a8  e1a0100a  mov      r1, sl                                   
2018f6ac  eb01c9b7  bl       #0x20201d90                              
2018f6b0  e3e00000  mvn      r0, #0                                   
2018f6b4  ea000021  b        #0x2018f740                              
2018f6b8  e3a00001  mov      r0, #1                                   
2018f6bc  eb02bdac  bl       #0x2023ed74                              
2018f6c0  e28aa001  add      sl, sl, #1                               
2018f6c4  eaffffef  b        #0x2018f688                              
2018f6c8  e59f0398  ldr      r0, [pc, #0x398]                         ; [0x2018fa68]=0x2025a40e
2018f6cc  eb01c9af  bl       #0x20201d90                              
2018f6d0  e59f8334  ldr      r8, [pc, #0x334]                         ; [0x2018fa0c]=0x10020000
2018f6d4  e3a07000  mov      r7, #0                                   
2018f6d8  e59fc37c  ldr      ip, [pc, #0x37c]                         ; [0x2018fa5c]=0x202923e4
2018f6dc  e59cc000  ldr      ip, [ip]                                 
2018f6e0  e1a03007  mov      r3, r7                                   
2018f6e4  e15c0003  cmp      ip, r3                                   
2018f6e8  9a000011  bls      #0x2018f734                              
2018f6ec  e59fc304  ldr      ip, [pc, #0x304]                         ; [0x2018f9f8]=0x2029a6f0
2018f6f0  e19c10b7  ldrh     r1, [ip, r7]                             
2018f6f4  e0880007  add      r0, r8, r7                               
2018f6f8  ebfff6a3  bl       #0x2018d18c                              
2018f6fc  e3700001  cmn      r0, #1                                   
2018f700  1a000004  bne      #0x2018f718                              
2018f704  e59f0360  ldr      r0, [pc, #0x360]                         ; [0x2018fa6c]=0x2025a423
2018f708  e1a01007  mov      r1, r7                                   
2018f70c  eb01c99f  bl       #0x20201d90                              
2018f710  e3e00000  mvn      r0, #0                                   
2018f714  ea000009  b        #0x2018f740                              
2018f718  e59fc31c  ldr      ip, [pc, #0x31c]                         ; [0x2018fa3c]=0xffff
2018f71c  e117000c  tst      r7, ip                                   
2018f720  1a000001  bne      #0x2018f72c                              
2018f724  e3a00001  mov      r0, #1                                   
2018f728  eb02bd91  bl       #0x2023ed74                              
2018f72c  e2877002  add      r7, r7, #2                               
2018f730  eaffffe8  b        #0x2018f6d8                              
2018f734  e59f0334  ldr      r0, [pc, #0x334]                         ; [0x2018fa70]=0x2025a456
2018f738  eb01c994  bl       #0x20201d90                              
2018f73c  e3a00000  mov      r0, #0                                   
2018f740  e28dd040  add      sp, sp, #0x40                            
2018f744  e8bd8f80  pop      {r7, r8, sb, sl, fp, pc}                 
2018f748  e92d4e00  push     {sb, sl, fp, lr}                         
2018f74c  e59fc320  ldr      ip, [pc, #0x320]                         ; [0x2018fa74]=0x10d8
2018f750  e04dd00c  sub      sp, sp, ip                               
2018f754  e3a00002  mov      r0, #2                                   
2018f758  e3a01001  mov      r1, #1                                   
2018f75c  e3a02006  mov      r2, #6                                   
2018f760  eb011eec  bl       #0x201d7318                              
2018f764  e1a0a000  mov      sl, r0                                   
2018f768  e37a0001  cmn      sl, #1                                   
2018f76c  0a00009d  beq      #0x2018f9e8                              
2018f770  e28d0004  add      r0, sp, #4                               
2018f774  e3a01010  mov      r1, #0x10                                
2018f778  eb023037  bl       #0x2021b85c                              
2018f77c  e3a0c010  mov      ip, #0x10                                
2018f780  e5cdc004  strb     ip, [sp, #4]                             
2018f784  e3a03002  mov      r3, #2                                   
2018f788  e5cd3005  strb     r3, [sp, #5]                             
2018f78c  e3a0c000  mov      ip, #0                                   
2018f790  e58dc008  str      ip, [sp, #8]                             
2018f794  e59f32dc  ldr      r3, [pc, #0x2dc]                         ; [0x2018fa78]=0xb018
2018f798  e1cd30b6  strh     r3, [sp, #6]                             
2018f79c  e28d1004  add      r1, sp, #4                               
2018f7a0  e1a0000a  mov      r0, sl                                   
2018f7a4  e3a02010  mov      r2, #0x10                                
2018f7a8  eb011f02  bl       #0x201d73b8                              
2018f7ac  e1a0000a  mov      r0, sl                                   
2018f7b0  e3a01001  mov      r1, #1                                   
2018f7b4  eb011f1c  bl       #0x201d742c                              
2018f7b8  e3a0c010  mov      ip, #0x10                                
2018f7bc  e58dc000  str      ip, [sp]                                 
2018f7c0  e28d1014  add      r1, sp, #0x14                            
2018f7c4  e1a0200d  mov      r2, sp                                   
2018f7c8  e1a0000a  mov      r0, sl                                   
2018f7cc  eb011f2f  bl       #0x201d7490                              
2018f7d0  e1a09000  mov      sb, r0                                   
2018f7d4  e28d10b8  add      r1, sp, #0xb8                            
2018f7d8  e1a00009  mov      r0, sb                                   
2018f7dc  e3a02b01  mov      r2, #0x400                               
2018f7e0  e3a03000  mov      r3, #0                                   
2018f7e4  eb01201a  bl       #0x201d7854                              
2018f7e8  e1a0b000  mov      fp, r0                                   
2018f7ec  e37b0001  cmn      fp, #1                                   
2018f7f0  0a000075  beq      #0x2018f9cc                              
2018f7f4  e59d20b8  ldr      r2, [sp, #0xb8]                          
2018f7f8  e3520000  cmp      r2, #0                                   
2018f7fc  0a000002  beq      #0x2018f80c                              
2018f800  e3520001  cmp      r2, #1                                   
2018f804  0a000019  beq      #0x2018f870                              
2018f808  ea00006f  b        #0x2018f9cc                              
2018f80c  e3a0c000  mov      ip, #0                                   
2018f810  e58dc0b8  str      ip, [sp, #0xb8]                          
2018f814  e3a03000  mov      r3, #0                                   
2018f818  e58d30c0  str      r3, [sp, #0xc0]                          
2018f81c  ebffff60  bl       #0x2018f5a4                              
2018f820  e3500000  cmp      r0, #0                                   
2018f824  1a000002  bne      #0x2018f834                              
2018f828  e3a0c000  mov      ip, #0                                   
2018f82c  e58dc0bc  str      ip, [sp, #0xbc]                          
2018f830  ea000001  b        #0x2018f83c                              
2018f834  e3e0c000  mvn      ip, #0                                   
2018f838  e58dc0bc  str      ip, [sp, #0xbc]                          
2018f83c  e28d10b8  add      r1, sp, #0xb8                            
2018f840  e1a00009  mov      r0, sb                                   
2018f844  e59f2230  ldr      r2, [pc, #0x230]                         ; [0x2018fa7c]=0x1020
2018f848  e3a03000  mov      r3, #0                                   
2018f84c  eb011f9c  bl       #0x201d76c4                              
2018f850  e1a0b000  mov      fp, r0                                   
2018f854  e37b0001  cmn      fp, #1                                   
2018f858  0a00005b  beq      #0x2018f9cc                              
2018f85c  e59dc0bc  ldr      ip, [sp, #0xbc]                          
2018f860  e35c0000  cmp      ip, #0                                   
2018f864  1a000058  bne      #0x2018f9cc                              
2018f868  ebfff48f  bl       #0x2018caac                              
2018f86c  ea000056  b        #0x2018f9cc                              
2018f870  e3a0c001  mov      ip, #1                                   
2018f874  e58dc0b8  str      ip, [sp, #0xb8]                          
2018f878  e59d20bc  ldr      r2, [sp, #0xbc]                          
2018f87c  e3520001  cmp      r2, #1                                   
2018f880  0a000002  beq      #0x2018f890                              
2018f884  e3520002  cmp      r2, #2                                   
2018f888  0a000027  beq      #0x2018f92c                              
2018f88c  ea00004e  b        #0x2018f9cc                              
2018f890  e3a0c094  mov      ip, #0x94                                
2018f894  e58dc0c0  str      ip, [sp, #0xc0]                          
2018f898  e3a03001  mov      r3, #1                                   
2018f89c  e58d30bc  str      r3, [sp, #0xbc]                          
2018f8a0  e59f01d8  ldr      r0, [pc, #0x1d8]                         ; [0x2018fa80]=0x2037a800
2018f8a4  e5900000  ldr      r0, [r0]                                 
2018f8a8  e3e01000  mvn      r1, #0                                   
2018f8ac  eb0030ec  bl       #0x2019bc64                              
2018f8b0  e28d0024  add      r0, sp, #0x24                            
2018f8b4  e3a01094  mov      r1, #0x94                                
2018f8b8  e3a02000  mov      r2, #0                                   
2018f8bc  eb00234a  bl       #0x201985ec                              
2018f8c0  e3700001  cmn      r0, #1                                   
2018f8c4  1a000004  bne      #0x2018f8dc                              
2018f8c8  e59f01b4  ldr      r0, [pc, #0x1b4]                         ; [0x2018fa84]=0x2025a477
2018f8cc  eb01c92f  bl       #0x20201d90                              
2018f8d0  e3e03000  mvn      r3, #0                                   
2018f8d4  e58d30bc  str      r3, [sp, #0xbc]                          
2018f8d8  ea000005  b        #0x2018f8f4                              
2018f8dc  e28d00d8  add      r0, sp, #0xd8                            
2018f8e0  e28d1024  add      r1, sp, #0x24                            
2018f8e4  e3a02094  mov      r2, #0x94                                
2018f8e8  eb01b8f5  bl       #0x201fdcc4                              
2018f8ec  e3a03000  mov      r3, #0                                   
2018f8f0  e58d30bc  str      r3, [sp, #0xbc]                          
2018f8f4  e59f0184  ldr      r0, [pc, #0x184]                         ; [0x2018fa80]=0x2037a800
2018f8f8  e5900000  ldr      r0, [r0]                                 
2018f8fc  eb003063  bl       #0x2019ba90                              
