004048cc  lui       $gp, 0xfc0                          
004048d0  addiu     $gp, $gp, 0x64b4                    
004048d4  addu      $gp, $gp, $t9                       
004048d8  addiu     $sp, $sp, -0x228                    
004048dc  sw        $ra, 0x220($sp)                     
004048e0  sw        $s3, 0x21c($sp)                     
004048e4  sw        $s2, 0x218($sp)                     
004048e8  sw        $s1, 0x214($sp)                     
004048ec  sw        $s0, 0x210($sp)                     
004048f0  sw        $gp, 0x10($sp)                      
004048f4  lb        $v0, ($a1)                          
004048f8  move      $s2, $a1                            
004048fc  move      $s3, $a0                            
00404900  beqz      $v0, 0x404b24                       
00404904  move      $s0, $a3                            
00404908  beqz      $a3, 0x40492c                       
0040490c  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00404910  lw        $t9, -0x7d58($gp)                      ; GOT[0x10003028] -> strncmp
00404914  addiu     $a1, $a1, 0x4fb8                       ; -> "Basic "
00404918  move      $a0, $a3                            
0040491c  jalr      $t9                                 
00404920  addiu     $a2, $zero, 6                       
00404924  beqz      $v0, 0x404950                       
00404928  lw        $gp, 0x10($sp)                      
0040492c  lw        $v0, -0x7cac($gp)                      ; GOT[0x100030d4] -> 0x10003240
00404930  lw        $a2, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00404934  lw        $t9, -0x7f24($gp)                      ; GOT[0x10002e5c] -> ct_syslog
00404938  lw        $a1, ($v0)                          
0040493c  addiu     $a2, $a2, 0x4fc0                       ; -> "Authentication fail"
00404940  jalr      $t9                                 
00404944  addiu     $a0, $zero, 6                       
00404948  b         0x404b2c                            
0040494c  lw        $gp, 0x10($sp)                      
00404950  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00404954  addiu     $a0, $s0, 6                         
00404958  addiu     $t5, $v0, 0x5988                    
0040495c  move      $a2, $zero                          
00404960  move      $a1, $zero                          
00404964  move      $v1, $zero                          
00404968  addiu     $t4, $zero, -1                      
0040496c  addiu     $t3, $zero, 1                       
00404970  addiu     $t2, $zero, 2                       
00404974  addiu     $t1, $zero, 3                       
00404978  b         0x404a58                            
0040497c  addiu     $a3, $sp, 0x18                      
00404980  addu      $v0, $v0, $t5                       
00404984  lw        $t0, ($v0)                          
00404988  bne       $t0, $t4, 0x404998                  
0040498c  nop                                           
00404990  b         0x404a50                            
00404994  move      $t0, $v1                            
00404998  beq       $a1, $t3, 0x4049d8                  
0040499c  slti      $v0, $a1, 2                         
004049a0  beqz      $v0, 0x4049b8                       
004049a4  nop                                           
004049a8  beqz      $a1, 0x4049d0                       
004049ac  nop                                           
004049b0  b         0x404a54                            
004049b4  addiu     $a0, $a0, 1                         
004049b8  beq       $a1, $t2, 0x404a04                  
004049bc  slti      $v0, $a2, 0x1f4                     
004049c0  bne       $a1, $t1, 0x404a50                  
004049c4  nop                                           
004049c8  b         0x404a30                            
004049cc  nop                                           
004049d0  b         0x404a50                            
004049d4  addiu     $a1, $zero, 1                       
004049d8  slti      $v0, $a2, 0x1f4                     
004049dc  beqz      $v0, 0x4049fc                       
004049e0  andi      $v0, $t0, 0x30                      
004049e4  sra       $v0, $v0, 4                         
004049e8  sll       $v1, $v1, 2                         
004049ec  or        $v1, $v1, $v0                       
004049f0  addu      $v0, $a3, $a2                       
004049f4  sb        $v1, ($v0)                          
004049f8  addiu     $a2, $a2, 1                         
004049fc  b         0x404a50                            
00404a00  addiu     $a1, $zero, 2                       
00404a04  beqz      $v0, 0x404a28                       
00404a08  andi      $v0, $v1, 0xf                       
00404a0c  andi      $v1, $t0, 0x3c                      
00404a10  sra       $v1, $v1, 2                         
00404a14  sll       $v0, $v0, 4                         
00404a18  or        $v0, $v0, $v1                       
00404a1c  addu      $v1, $a3, $a2                       
00404a20  sb        $v0, ($v1)                          
00404a24  addiu     $a2, $a2, 1                         
00404a28  b         0x404a50                            
00404a2c  addiu     $a1, $zero, 3                       
00404a30  beqz      $v0, 0x404a50                       
00404a34  move      $a1, $zero                          
00404a38  andi      $v0, $v1, 3                         
00404a3c  sll       $v0, $v0, 6                         
00404a40  addu      $v1, $a3, $a2                       
00404a44  or        $v0, $v0, $t0                       
00404a48  sb        $v0, ($v1)                          
00404a4c  addiu     $a2, $a2, 1                         
00404a50  addiu     $a0, $a0, 1                         
00404a54  move      $v1, $t0                            
00404a58  lb        $v0, ($a0)                          
00404a5c  bnez      $v0, 0x404980                       
00404a60  sll       $v0, $v0, 2                         
00404a64  addiu     $s0, $sp, 0x18                      
00404a68  addu      $v0, $s0, $a2                       
00404a6c  lw        $t9, -0x7f5c($gp)                      ; GOT[0x10002e24] -> strchr
00404a70  sb        $zero, ($v0)                        
00404a74  move      $a0, $s0                            
00404a78  jalr      $t9                                 
00404a7c  addiu     $a1, $zero, 0x3a                    
00404a80  beqz      $v0, 0x404b2c                       
00404a84  lw        $gp, 0x10($sp)                      
00404a88  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00404a8c  lw        $t9, -0x7e20($gp)                      ; GOT[0x10002f60] -> strcmp
00404a90  sb        $zero, ($v0)                        
00404a94  addiu     $a1, $a1, 0x4fd4                       ; -> "ffadmin"
00404a98  move      $a0, $s0                            
00404a9c  jalr      $t9                                 
00404aa0  addiu     $s1, $v0, 1                         
00404aa4  bnez      $v0, 0x404ac8                       
00404aa8  lw        $gp, 0x10($sp)                      
00404aac  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00404ab0  lw        $t9, -0x7e20($gp)                      ; GOT[0x10002f60] -> strcmp
00404ab4  addiu     $a1, $a1, 0x4fdc                       ; -> "ffadminff"
00404ab8  jalr      $t9                                 
00404abc  move      $a0, $s1                            
00404ac0  beqz      $v0, 0x404b24                       
00404ac4  lw        $gp, 0x10($sp)                      
00404ac8  lw        $t9, -0x7d94($gp)                      ; GOT[0x10002fec] -> crypt
00404acc  move      $a0, $s0                            
00404ad0  jalr      $t9                                 
00404ad4  move      $a1, $s3                            
00404ad8  lw        $gp, 0x10($sp)                      
00404adc  move      $a0, $v0                            
00404ae0  lw        $t9, -0x7e20($gp)                      ; GOT[0x10002f60] -> strcmp
00404ae4  jalr      $t9                                 
00404ae8  move      $a1, $s3                            
00404aec  bnez      $v0, 0x404b2c                       
00404af0  lw        $gp, 0x10($sp)                      
00404af4  lw        $t9, -0x7d94($gp)                      ; GOT[0x10002fec] -> crypt
00404af8  move      $a0, $s1                            
00404afc  jalr      $t9                                 
00404b00  move      $a1, $s2                            
00404b04  lw        $gp, 0x10($sp)                      
00404b08  move      $a0, $v0                            
00404b0c  lw        $t9, -0x7e20($gp)                      ; GOT[0x10002f60] -> strcmp
00404b10  jalr      $t9                                 
00404b14  move      $a1, $s2                            
00404b18  lw        $gp, 0x10($sp)                      
00404b1c  b         0x404b30                            
00404b20  sltiu     $v0, $v0, 1                         
00404b24  b         0x404b30                            
00404b28  addiu     $v0, $zero, 1                       
00404b2c  move      $v0, $zero                          
00404b30  lw        $ra, 0x220($sp)                     
00404b34  lw        $s3, 0x21c($sp)                     
00404b38  lw        $s2, 0x218($sp)                     
00404b3c  lw        $s1, 0x214($sp)                     
00404b40  lw        $s0, 0x210($sp)                     
00404b44  jr        $ra                                 
00404b48  addiu     $sp, $sp, 0x228                     
