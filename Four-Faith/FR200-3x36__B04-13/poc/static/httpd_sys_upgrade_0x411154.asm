00411154  lui       $gp, 0xfc0                          
00411158  addiu     $gp, $gp, -0x63d4                   
0041115c  addu      $gp, $gp, $t9                       
00411160  addiu     $sp, $sp, -0x170                    
00411164  sw        $ra, 0x16c($sp)                     
00411168  sw        $fp, 0x168($sp)                     
0041116c  sw        $s7, 0x164($sp)                     
00411170  sw        $s6, 0x160($sp)                     
00411174  sw        $s5, 0x15c($sp)                     
00411178  sw        $s4, 0x158($sp)                     
0041117c  sw        $s3, 0x154($sp)                     
00411180  sw        $s2, 0x150($sp)                     
00411184  sw        $s1, 0x14c($sp)                     
00411188  sw        $s0, 0x148($sp)                     
0041118c  sw        $gp, 0x18($sp)                      
00411190  lw        $t9, -0x7ee4($gp)                      ; GOT[0x10002e9c] -> getRouterBrand
00411194  move      $fp, $a2                            
00411198  move      $s2, $a0                            
0041119c  jalr      $t9                                 
004111a0  move      $s5, $a1                            
004111a4  lw        $gp, 0x18($sp)                      
004111a8  move      $s4, $v0                            
004111ac  lw        $v1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004111b0  lw        $a2, ($fp)                          
004111b4  addiu     $v0, $v1, -0x6030                      ; -> "/tmp/uploadXXXXXX"
004111b8  lw        $a1, 8($v0)                         
004111bc  lhu       $t0, 0x10($v0)                      
004111c0  lw        $v1, -0x6030($v1)                   
004111c4  lw        $a0, 4($v0)                         
004111c8  lw        $a3, 0xc($v0)                       
004111cc  addiu     $a2, $a2, 0xfff                     
004111d0  addiu     $v0, $zero, -0x1000                 
004111d4  sw        $a1, 0x64($sp)                      
004111d8  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004111dc  lw        $t9, -0x7e50($gp)                      ; GOT[0x10002f30] -> sprintf
004111e0  and       $a2, $a2, $v0                       
004111e4  addiu     $s0, $sp, 0x6e                      
004111e8  sw        $v1, 0x5c($sp)                      
004111ec  sw        $a0, 0x60($sp)                      
004111f0  sw        $a3, 0x68($sp)                      
004111f4  sh        $t0, 0x6c($sp)                      
004111f8  addiu     $a1, $a1, 0x6860                       ; -> "%d"
004111fc  addiu     $a2, $a2, -0x1000                   
00411200  move      $a0, $s0                            
00411204  jalr      $t9                                 
00411208  sw        $zero, 0x24($sp)                    
0041120c  lw        $gp, 0x18($sp)                      
00411210  lw        $t9, -0x7f18($gp)                      ; GOT[0x10002e68] -> atoi
00411214  jalr      $t9                                 
00411218  move      $a0, $s0                            
0041121c  lui       $v1, 0xf4                           
00411220  ori       $v1, $v1, 0x2401                    
00411224  slt       $v0, $v0, $v1                       
00411228  bnez      $v0, 0x411238                       
0041122c  lw        $gp, 0x18($sp)                      
00411230  b         0x41137c                            
00411234  addiu     $v0, $zero, -1                      
00411238  lw        $v1, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
0041123c  lw        $t9, -0x7d2c($gp)                      ; GOT[0x10003054] -> _eval
00411240  addiu     $v0, $v1, 0x3f4                     
00411244  lw        $a0, 4($v0)                         
00411248  lw        $v0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
0041124c  lw        $v1, 0x3f4($v1)                     
00411250  addiu     $s1, $v0, -0x6240                      ; -> "write"
00411254  addiu     $v0, $sp, 0x5c                      
00411258  sw        $a0, 0x2c($sp)                      
0041125c  sw        $v0, 0x40($sp)                      
00411260  sw        $s0, 0x44($sp)                      
00411264  sw        $v1, 0x28($sp)                      
00411268  sw        $s1, 0x3c($sp)                      
0041126c  sw        $zero, 0x48($sp)                    
00411270  jalr      $t9                                 
00411274  addiu     $a0, $sp, 0x28                      
00411278  beqz      $s2, 0x4112ac                       
0041127c  lw        $gp, 0x18($sp)                      
00411280  lw        $v0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411284  lw        $t9, -0x7d2c($gp)                      ; GOT[0x10003054] -> _eval
00411288  addiu     $v0, $v0, -0x6238                      ; -> "linux"
0041128c  sw        $s1, 0x4c($sp)                      
00411290  sw        $s2, 0x50($sp)                      
00411294  sw        $v0, 0x54($sp)                      
00411298  sw        $zero, 0x58($sp)                    
0041129c  jalr      $t9                                 
004112a0  addiu     $a0, $sp, 0x4c                      
004112a4  b         0x411ae0                            
004112a8  lw        $gp, 0x18($sp)                      
004112ac  lw        $t9, -0x7dd0($gp)                      ; GOT[0x10002fb0] -> C_led
004112b0  jalr      $t9                                 
004112b4  addiu     $a0, $zero, 1                       
004112b8  lw        $gp, 0x18($sp)                      
004112bc  lw        $v0, -0x7eb0($gp)                      ; GOT[0x10002ed0] -> 0x100032b0
004112c0  lw        $t9, -0x7f0c($gp)                      ; GOT[0x10002e74] -> buf_to_file
004112c4  lw        $v0, ($v0)                          
004112c8  beqz      $v0, 0x4112e0                       
004112cc  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004112d0  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004112d4  addiu     $a0, $a0, -0x6230                      ; -> "/tmp/action"
004112d8  b         0x4112ec                            
004112dc  addiu     $a1, $a1, -0x6224                      ; -> "ACT_WEBS_UPGRADE"
004112e0  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004112e4  addiu     $a0, $a0, -0x6230                      ; -> "lang_pack/filterSum_ch.js"
004112e8  addiu     $a1, $a1, -0x6210                      ; -> "ACT_WEB_UPGRADE"
004112ec  jalr      $t9                                 
004112f0  nop                                           
004112f4  lw        $gp, 0x18($sp)                      
004112f8  lw        $v0, -0x7eb0($gp)                      ; GOT[0x10002ed0] -> 0x100032b0
004112fc  lw        $v0, ($v0)                          
00411300  bnez      $v0, 0x411384                       
00411304  addiu     $v0, $zero, -1                      
00411308  lw        $t9, -0x7f20($gp)                      ; GOT[0x10002e60] -> fileno
0041130c  jalr      $t9                                 
00411310  lw        $a0, ($s5)                          
00411314  lw        $gp, 0x18($sp)                      
00411318  move      $a0, $v0                            
0041131c  lw        $t9, -0x7f8c($gp)                      ; GOT[0x10002df4] -> fcntl
00411320  jalr      $t9                                 
00411324  addiu     $a1, $zero, 3                       
00411328  move      $s0, $v0                            
0041132c  bltz      $v0, 0x411368                       
00411330  lw        $gp, 0x18($sp)                      
00411334  lw        $t9, -0x7f20($gp)                      ; GOT[0x10002e60] -> fileno
00411338  jalr      $t9                                 
0041133c  lw        $a0, ($s5)                          
00411340  lw        $gp, 0x18($sp)                      
00411344  move      $a0, $v0                            
00411348  lw        $t9, -0x7f8c($gp)                      ; GOT[0x10002df4] -> fcntl
0041134c  addiu     $a1, $zero, 4                       
00411350  jalr      $t9                                 
00411354  ori       $a2, $s0, 0x80                      
00411358  bltz      $v0, 0x411368                       
0041135c  lw        $gp, 0x18($sp)                      
00411360  b         0x411388                            
00411364  sw        $s0, 0x144($sp)                     
00411368  lw        $t9, -0x7ef0($gp)                      ; GOT[0x10002e90] -> __errno_location
0041136c  jalr      $t9                                 
00411370  nop                                           
00411374  lw        $v0, ($v0)                          
00411378  lw        $gp, 0x18($sp)                      
0041137c  b         0x411a50                            
00411380  sw        $v0, 0x24($sp)                      
00411384  sw        $v0, 0x144($sp)                     
00411388  lw        $t9, -0x7c28($gp)                      ; GOT[0x10003158] -> malloc
0041138c  jalr      $t9                                 
00411390  addiu     $a0, $zero, 0x1000                  
00411394  move      $s1, $v0                            
00411398  bnez      $v0, 0x4113a8                       
0041139c  lw        $gp, 0x18($sp)                      
004113a0  b         0x41137c                            
004113a4  addiu     $v0, $zero, 0xc                     
004113a8  lw        $v1, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
004113ac  lw        $t9, -0x7d2c($gp)                      ; GOT[0x10003054] -> _eval
004113b0  addiu     $v0, $v1, 0x3e8                     
004113b4  lw        $a0, 8($v0)                         
004113b8  lw        $v1, 0x3e8($v1)                     
004113bc  lw        $v0, 4($v0)                         
004113c0  sw        $a0, 0x38($sp)                      
004113c4  sw        $v1, 0x30($sp)                      
004113c8  sw        $v0, 0x34($sp)                      
004113cc  jalr      $t9                                 
004113d0  addiu     $a0, $sp, 0x30                      
004113d4  lw        $gp, 0x18($sp)                      
004113d8  addiu     $s6, $zero, 0x1000                  
004113dc  move      $s3, $zero                          
004113e0  move      $s7, $zero                          
004113e4  sw        $zero, 0x140($sp)                   
004113e8  b         0x4119a0                            
004113ec  sw        $zero, 0x13c($sp)                   
004113f0  lw        $v0, ($v0)                          
004113f4  beqz      $v0, 0x411428                       
004113f8  lw        $t9, -0x7f20($gp)                      ; GOT[0x10002e60] -> fileno
004113fc  slt       $v0, $v1, $s6                       
00411400  movn      $s6, $v1, $v0                       
00411404  lw        $t9, -0x7fa0($gp)                      ; GOT[0x10002de0] -> 0x403f84
00411408  move      $a0, $s1                            
0041140c  addiu     $a1, $zero, 1                       
00411410  move      $a2, $s6                            
00411414  jalr      $t9                                 
00411418  move      $a3, $s5                            
0041141c  lw        $gp, 0x18($sp)                      
00411420  b         0x4114a8                            
00411424  move      $s2, $v0                            
00411428  jalr      $t9                                 
0041142c  lw        $a0, ($s5)                          
00411430  lw        $gp, 0x18($sp)                      
00411434  move      $a0, $v0                            
00411438  lw        $t9, -0x7efc($gp)                      ; GOT[0x10002e84] -> waitfor
0041143c  jalr      $t9                                 
00411440  addiu     $a1, $zero, 5                       
00411444  lw        $gp, 0x18($sp)                      
00411448  lw        $t0, 0x13c($sp)                     
0041144c  slt       $v0, $zero, $v0                     
00411450  addiu     $v1, $zero, 1                       
00411454  lw        $t9, -0x7b7c($gp)                      ; GOT[0x10003204] -> safe_fread
00411458  movz      $t0, $v1, $v0                       
0041145c  lw        $a3, ($s5)                          
00411460  move      $a0, $s1                            
00411464  addiu     $a1, $zero, 1                       
00411468  move      $a2, $s6                            
0041146c  jalr      $t9                                 
00411470  sw        $t0, 0x13c($sp)                     
00411474  move      $s2, $v0                            
00411478  bnez      $v0, 0x4114a8                       
0041147c  lw        $gp, 0x18($sp)                      
00411480  lw        $t9, -0x7d38($gp)                      ; GOT[0x10003048] -> ferror
00411484  jalr      $t9                                 
00411488  lw        $a0, ($s5)                          
0041148c  bnez      $v0, 0x4119ac                       
00411490  lw        $gp, 0x18($sp)                      
00411494  lw        $t9, -0x7c20($gp)                      ; GOT[0x10003160] -> feof
00411498  jalr      $t9                                 
0041149c  lw        $a0, ($s5)                          
004114a0  bnez      $v0, 0x4119ac                       
004114a4  lw        $gp, 0x18($sp)                      
004114a8  bnez      $s7, 0x411940                       
004114ac  move      $a2, $s1                            
004114b0  addiu     $a3, $sp, 0xac                      
004114b4  addiu     $t0, $s1, 0x40                      
004114b8  lwl       $v0, 3($a2)                         
004114bc  lwl       $v1, 7($a2)                         
004114c0  lwl       $a0, 0xb($a2)                       
004114c4  lwl       $a1, 0xf($a2)                       
004114c8  lwr       $v0, ($a2)                          
004114cc  lwr       $v1, 4($a2)                         
004114d0  lwr       $a0, 8($a2)                         
004114d4  lwr       $a1, 0xc($a2)                       
004114d8  addiu     $a2, $a2, 0x10                      
004114dc  sw        $v0, ($a3)                          
004114e0  sw        $v1, 4($a3)                         
004114e4  sw        $a0, 8($a3)                         
004114e8  sw        $a1, 0xc($a3)                       
004114ec  bne       $a2, $t0, 0x4114b8                  
004114f0  addiu     $a3, $a3, 0x10                      
004114f4  addiu     $t0, $sp, 0xec                      
004114f8  addiu     $a2, $sp, 0xac                      
004114fc  move      $a3, $t0                            
00411500  lw        $v0, ($a2)                          
00411504  lw        $v1, 4($a2)                         
00411508  lw        $a0, 8($a2)                         
0041150c  lw        $a1, 0xc($a2)                       
00411510  addiu     $a2, $a2, 0x10                      
00411514  sw        $v0, ($a3)                          
00411518  sw        $v1, 4($a3)                         
0041151c  sw        $a0, 8($a3)                         
00411520  sw        $a1, 0xc($a3)                       
00411524  bne       $a2, $t0, 0x411500                  
00411528  addiu     $a3, $a3, 0x10                      
0041152c  lw        $a3, 0xec($sp)                      
00411530  lui       $v0, 0xff                           
00411534  srl       $a0, $a3, 8                         
00411538  sll       $a1, $a3, 8                         
0041153c  and       $a1, $a1, $v0                       
00411540  andi      $a0, $a0, 0xff00                    
00411544  srl       $v1, $a3, 0x18                      
00411548  sll       $v0, $a3, 0x18                      
0041154c  or        $v1, $v1, $a0                       
00411550  or        $v0, $v0, $a1                       
00411554  or        $a1, $v1, $v0                       
00411558  lui       $v0, 0x2705                         
0041155c  ori       $a2, $v0, 0x1956                    
00411560  lbu       $v1, 0x10a($sp)                     
00411564  bne       $a1, $a2, 0x411abc                  
00411568  lbu       $a0, 0x109($sp)                     
0041156c  addiu     $v0, $zero, 5                       
00411570  bne       $a0, $v0, 0x411a94                  
00411574  lw        $t9, -0x7fb0($gp)                      ; GOT[0x10002dd0] -> APP_TRACE
00411578  addiu     $v0, $zero, 2                       
0041157c  bne       $v1, $v0, 0x411aa0                  
00411580  lw        $t9, -0x7c54($gp)                      ; GOT[0x1000312c] -> mktemp
00411584  addiu     $s0, $sp, 0x5c                      
00411588  jalr      $t9                                 
0041158c  move      $a0, $s0                            
00411590  beqz      $v0, 0x4115f4                       
00411594  lw        $gp, 0x18($sp)                      
00411598  lw        $t9, -0x7cfc($gp)                      ; GOT[0x10003084] -> mkfifo
0041159c  move      $a0, $s0                            
004115a0  jalr      $t9                                 
004115a4  addiu     $a1, $zero, 0x1c0                   
004115a8  bltz      $v0, 0x4115f4                       
004115ac  lw        $gp, 0x18($sp)                      
004115b0  lw        $t9, -0x7f9c($gp)                      ; GOT[0x10002de4] -> _evalpid
004115b4  addiu     $a0, $sp, 0x3c                      
004115b8  move      $a1, $zero                          
004115bc  move      $a2, $zero                          
004115c0  jalr      $t9                                 
004115c4  addiu     $a3, $sp, 0x20                      
004115c8  sw        $v0, 0x24($sp)                      
004115cc  bnez      $v0, 0x411a2c                       
004115d0  lw        $gp, 0x18($sp)                      
004115d4  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004115d8  lw        $t9, -0x7dd8($gp)                      ; GOT[0x10002fa8] -> fopen
004115dc  move      $a0, $s0                            
004115e0  jalr      $t9                                 
004115e4  addiu     $a1, $a1, -0x775c                   
004115e8  move      $s3, $v0                            
004115ec  bnez      $v0, 0x411608                       
004115f0  lw        $gp, 0x18($sp)                      
004115f4  lw        $v0, 0x24($sp)                      
004115f8  bnez      $v0, 0x411a2c                       
004115fc  lw        $t9, -0x7ef0($gp)                      ; GOT[0x10002e90] -> __errno_location
00411600  b         0x411a18                            
00411604  nop                                           
00411608  lb        $v1, 0xd($s1)                       
0041160c  lb        $v0, 0xc($s1)                       
00411610  lw        $a2, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411614  lw        $t9, -0x7ba8($gp)                      ; GOT[0x100031d8] -> snprintf
00411618  lb        $a3, 0xb($s1)                       
0041161c  addiu     $s0, $sp, 0x82                      
00411620  sw        $v1, 0x14($sp)                      
00411624  addiu     $a2, $a2, -0x61b4                      ; -> "v%d.%d.%d"
00411628  move      $a0, $s0                            
0041162c  addiu     $a1, $zero, 0x28                    
00411630  jalr      $t9                                 
00411634  sw        $v0, 0x10($sp)                      
00411638  lw        $gp, 0x18($sp)                      
0041163c  lw        $v1, 0x130($sp)                     
00411640  lw        $v0, -0x7e78($gp)                      ; GOT[0x10002f08] -> 0x0
00411644  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411648  lw        $a0, ($v0)                          
0041164c  lw        $v0, 0x134($sp)                     
00411650  lw        $t9, -0x7cdc($gp)                      ; GOT[0x100030a4] -> fprintf
00411654  lw        $a3, 0x138($sp)                     
00411658  sw        $v1, 0x14($sp)                      
0041165c  addiu     $a1, $a1, -0x61a8                      ; -> "upgrade_ver[%s] upgrade_ver[%ld] intel_ver[%ld] 4712_ver[%ld]
"
00411660  move      $a2, $s0                            
00411664  jalr      $t9                                 
00411668  sw        $v0, 0x10($sp)                      
0041166c  lw        $gp, 0x18($sp)                      
00411670  lw        $t9, -0x7e3c($gp)                      ; GOT[0x10002f44] -> convert_ver
00411674  jalr      $t9                                 
00411678  move      $a0, $s0                            
0041167c  lw        $gp, 0x18($sp)                      
00411680  sw        $v0, 0x138($sp)                     
00411684  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411688  lw        $t9, -0x7e3c($gp)                      ; GOT[0x10002f44] -> convert_ver
0041168c  jalr      $t9                                 
00411690  addiu     $a0, $a0, -0x6168                      ; -> "v1.41.8"
00411694  lw        $gp, 0x18($sp)                      
00411698  sw        $v0, 0x134($sp)                     
0041169c  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004116a0  lw        $t9, -0x7e3c($gp)                      ; GOT[0x10002f44] -> convert_ver
004116a4  jalr      $t9                                 
004116a8  addiu     $a0, $a0, -0x6160                      ; -> "v1.50.0"
004116ac  sw        $v0, 0x130($sp)                     
004116b0  addiu     $v0, $zero, 0x7518                  
004116b4  bne       $s4, $v0, 0x4116d4                  
004116b8  lw        $gp, 0x18($sp)                      
004116bc  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004116c0  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004116c4  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
004116c8  addiu     $a0, $a0, -0x6158                      ; -> "boardrev"
004116cc  b         0x4116f4                            
004116d0  addiu     $a1, $a1, -0x614c                      ; -> "0x1307"
004116d4  addiu     $v0, $zero, 0x5c16                  
004116d8  bne       $s4, $v0, 0x41170c                  
004116dc  ori       $v0, $zero, 0xab15                  
004116e0  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004116e4  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004116e8  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
004116ec  addiu     $a0, $a0, -0x6144                      ; -> "boot_hw_model"
004116f0  addiu     $a1, $a1, -0x6134                      ; -> "E300"
004116f4  jalr      $t9                                 
004116f8  nop                                           
004116fc  bnez      $v0, 0x41171c                       
00411700  lw        $gp, 0x18($sp)                      
00411704  b         0x4117f8                            
00411708  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
0041170c  beq       $s4, $v0, 0x41171c                  
00411710  ori       $v0, $zero, 0xa816                  
00411714  bne       $s4, $v0, 0x4117bc                  
00411718  ori       $v0, $zero, 0xac13                  
0041171c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411720  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
00411724  addiu     $a1, $a1, -0x612c                      ; -> "32XN"
00411728  move      $a0, $s1                            
0041172c  jalr      $t9                                 
00411730  addiu     $a2, $zero, 4                       
00411734  beqz      $v0, 0x411814                       
00411738  lw        $gp, 0x18($sp)                      
0041173c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411740  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
00411744  addiu     $a1, $a1, -0x6124                      ; -> "61XN"
00411748  move      $a0, $s1                            
0041174c  jalr      $t9                                 
00411750  addiu     $a2, $zero, 4                       
00411754  beqz      $v0, 0x411814                       
00411758  lw        $gp, 0x18($sp)                      
0041175c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411760  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
00411764  addiu     $a1, $a1, -0x611c                      ; -> "3200"
00411768  move      $a0, $s1                            
0041176c  jalr      $t9                                 
00411770  addiu     $a2, $zero, 4                       
00411774  beqz      $v0, 0x411814                       
00411778  lw        $gp, 0x18($sp)                      
0041177c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411780  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
00411784  addiu     $a1, $a1, -0x6114                      ; -> "4200"
00411788  move      $a0, $s1                            
0041178c  jalr      $t9                                 
00411790  addiu     $a2, $zero, 4                       
00411794  beqz      $v0, 0x411814                       
00411798  lw        $gp, 0x18($sp)                      
0041179c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004117a0  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
004117a4  addiu     $a1, $a1, -0x610c                      ; -> "NV60"
004117a8  move      $a0, $s1                            
004117ac  jalr      $t9                                 
004117b0  addiu     $a2, $zero, 4                       
004117b4  b         0x4117e8                            
004117b8  lw        $gp, 0x18($sp)                      
004117bc  beq       $s4, $v0, 0x4117cc                  
004117c0  ori       $v0, $zero, 0xb014                  
004117c4  bne       $s4, $v0, 0x4117f8                  
004117c8  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004117cc  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004117d0  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
004117d4  addiu     $a1, $a1, -0x6104                      ; -> "NV64"
004117d8  move      $a0, $s1                            
004117dc  jalr      $t9                                 
004117e0  addiu     $a2, $zero, 4                       
004117e4  lw        $gp, 0x18($sp)                      
004117e8  beqz      $v0, 0x411814                       
004117ec  lw        $t9, -0x7fc0($gp)                      ; GOT[0x10002dc0] -> free
004117f0  b         0x411a30                            
004117f4  nop                                           
004117f8  lw        $t9, -0x7d8c($gp)                      ; GOT[0x10002ff4] -> memcmp
004117fc  addiu     $a1, $a1, -0x610c                      ; -> "lang_pack/ipv6_en.js"
00411800  move      $a0, $s1                            
00411804  jalr      $t9                                 
00411808  addiu     $a2, $zero, 4                       
0041180c  beqz      $v0, 0x411a2c                       
00411810  lw        $gp, 0x18($sp)                      
00411814  lw        $t9, -0x7c4c($gp)                      ; GOT[0x10003134] -> check_hw_type
00411818  jalr      $t9                                 
0041181c  nop                                           
00411820  addiu     $v1, $zero, 1                       
00411824  bne       $v0, $v1, 0x411880                  
00411828  lw        $gp, 0x18($sp)                      
0041182c  lw        $a0, 0x138($sp)                     
00411830  lw        $t0, 0x130($sp)                     
00411834  slt       $v0, $a0, $t0                       
00411838  beqz      $v0, 0x411884                       
0041183c  lw        $s0, -0x7e78($gp)                      ; GOT[0x10002f08] -> 0x0
00411840  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411844  lw        $t9, -0x7f60($gp)                      ; GOT[0x10002e20] -> fputs
00411848  lw        $a1, ($s0)                          
0041184c  jalr      $t9                                 
00411850  addiu     $a0, $a0, -0x60fc                      ; -> "The old firmware version can't support bcm4712 chipset
"
00411854  lw        $gp, 0x18($sp)                      
00411858  lw        $a0, ($s0)                          
0041185c  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411860  lw        $a3, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411864  lw        $t9, -0x7cdc($gp)                      ; GOT[0x100030a4] -> fprintf
00411868  addiu     $a1, $a1, -0x60c4                      ; -> "Can't downgrade to this old firmware version (%s), must be above %s(included)
"
0041186c  addiu     $a3, $a3, -0x6160                      ; -> "v1.50.0"
00411870  jalr      $t9                                 
00411874  addiu     $a2, $sp, 0x82                      
00411878  b         0x411940                            
0041187c  lw        $gp, 0x18($sp)                      
00411880  lw        $s0, -0x7e78($gp)                      ; GOT[0x10002f08] -> 0x0
00411884  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411888  lw        $t9, -0x7f60($gp)                      ; GOT[0x10002e20] -> fputs
0041188c  lw        $a1, ($s0)                          
00411890  jalr      $t9                                 
00411894  addiu     $a0, $a0, -0x6074                      ; -> "code pattern correct!
"
00411898  lw        $gp, 0x18($sp)                      
0041189c  addiu     $a0, $zero, 0x10                    
004118a0  lw        $t9, -0x7c94($gp)                      ; GOT[0x100030ec] -> APP_DUMP_BUFFER
004118a4  jalr      $t9                                 
004118a8  move      $a1, $s1                            
004118ac  lw        $v0, ($fp)                          
004118b0  lw        $gp, 0x18($sp)                      
004118b4  lb        $a1, 3($s1)                         
004118b8  subu      $v0, $v0, $s2                       
004118bc  lb        $v1, 2($s1)                         
004118c0  lb        $a2, ($s1)                          
004118c4  lb        $a3, 1($s1)                         
004118c8  lw        $a0, ($s0)                          
004118cc  sw        $v0, ($fp)                          
004118d0  sw        $a1, 0x14($sp)                      
004118d4  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
004118d8  lw        $t9, -0x7cdc($gp)                      ; GOT[0x100030a4] -> fprintf
004118dc  sw        $v1, 0x10($sp)                      
004118e0  jalr      $t9                                 
004118e4  addiu     $a1, $a1, -0x605c                      ; -> "%x,%x,%x,%x
"
004118e8  lbu       $v1, ($s1)                          
004118ec  addiu     $v0, $zero, 0x27                    
004118f0  bne       $v1, $v0, 0x411a2c                  
004118f4  lw        $gp, 0x18($sp)                      
004118f8  lbu       $v1, 1($s1)                         
004118fc  addiu     $v0, $zero, 5                       
00411900  bne       $v1, $v0, 0x411a2c                  
00411904  addiu     $v0, $zero, 0x19                    
00411908  lbu       $v1, 2($s1)                         
0041190c  bne       $v1, $v0, 0x411a2c                  
00411910  addiu     $v0, $zero, 0x56                    
00411914  lbu       $v1, 3($s1)                         
00411918  bne       $v1, $v0, 0x411a2c                  
0041191c  lw        $t9, -0x7cd0($gp)                      ; GOT[0x100030b0] -> safe_fwrite
00411920  move      $a2, $s2                            
00411924  move      $a0, $s1                            
00411928  addiu     $a1, $zero, 1                       
0041192c  jalr      $t9                                 
00411930  move      $a3, $s3                            
00411934  lw        $gp, 0x18($sp)                      
00411938  b         0x4119a0                            
0041193c  addiu     $s7, $zero, 1                       
00411940  lw        $v0, ($fp)                          
00411944  lw        $t9, -0x7cd0($gp)                      ; GOT[0x100030b0] -> safe_fwrite
00411948  subu      $v0, $v0, $s2                       
0041194c  move      $a0, $s1                            
00411950  addiu     $a1, $zero, 1                       
00411954  move      $a2, $s2                            
00411958  move      $a3, $s3                            
0041195c  jalr      $t9                                 
00411960  sw        $v0, ($fp)                          
00411964  lw        $v0, 0x140($sp)                     
00411968  lw        $gp, 0x18($sp)                      
0041196c  addu      $v0, $v0, $s2                       
00411970  sw        $v0, 0x140($sp)                     
00411974  lw        $v0, -0x7e78($gp)                      ; GOT[0x10002f08] -> 0x0
00411978  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
0041197c  lw        $t9, -0x7cdc($gp)                      ; GOT[0x100030a4] -> fprintf
00411980  lw        $a0, ($v0)                          
00411984  lw        $a2, 0x140($sp)                     
00411988  jalr      $t9                                 
0041198c  addiu     $a1, $a1, -0x604c                   
00411990  lw        $v1, 0x13c($sp)                     
00411994  bnez      $v1, 0x4119ac                       
00411998  lw        $gp, 0x18($sp)                      
0041199c  addiu     $s7, $s7, 1                         
004119a0  lw        $v1, ($fp)                          
004119a4  bnez      $v1, 0x4113f0                       
004119a8  lw        $v0, -0x7eb0($gp)                      ; GOT[0x10002ed0] -> 0x100032b0
004119ac  lw        $t9, -0x7e08($gp)                      ; GOT[0x10002f78] -> fclose
004119b0  jalr      $t9                                 
004119b4  move      $a0, $s3                            
004119b8  lw        $gp, 0x18($sp)                      
004119bc  lw        $a0, 0x20($sp)                      
004119c0  lw        $t9, -0x7b68($gp)                      ; GOT[0x10003218] -> waitpid
004119c4  addiu     $a1, $sp, 0x24                      
004119c8  jalr      $t9                                 
004119cc  move      $a2, $zero                          
004119d0  lw        $gp, 0x18($sp)                      
004119d4  lw        $v0, -0x7eb0($gp)                      ; GOT[0x10002ed0] -> 0x100032b0
004119d8  lw        $v0, ($v0)                          
004119dc  bnez      $v0, 0x411a2c                       
004119e0  move      $s3, $zero                          
004119e4  lw        $t9, -0x7f20($gp)                      ; GOT[0x10002e60] -> fileno
004119e8  jalr      $t9                                 
004119ec  lw        $a0, ($s5)                          
004119f0  lw        $gp, 0x18($sp)                      
004119f4  lw        $a2, 0x144($sp)                     
004119f8  lw        $t9, -0x7f8c($gp)                      ; GOT[0x10002df4] -> fcntl
004119fc  move      $a0, $v0                            
00411a00  jalr      $t9                                 
00411a04  addiu     $a1, $zero, 4                       
00411a08  bgez      $v0, 0x411ad8                       
00411a0c  lw        $gp, 0x18($sp)                      
00411a10  lw        $t9, -0x7ef0($gp)                      ; GOT[0x10002e90] -> __errno_location
00411a14  move      $s3, $zero                          
00411a18  jalr      $t9                                 
00411a1c  nop                                           
00411a20  lw        $v0, ($v0)                          
00411a24  lw        $gp, 0x18($sp)                      
00411a28  sw        $v0, 0x24($sp)                      
00411a2c  lw        $t9, -0x7fc0($gp)                      ; GOT[0x10002dc0] -> free
00411a30  jalr      $t9                                 
00411a34  move      $a0, $s1                            
00411a38  beqz      $s3, 0x411a50                       
00411a3c  lw        $gp, 0x18($sp)                      
00411a40  lw        $t9, -0x7e08($gp)                      ; GOT[0x10002f78] -> fclose
00411a44  jalr      $t9                                 
00411a48  move      $a0, $s3                            
00411a4c  lw        $gp, 0x18($sp)                      
00411a50  lw        $t9, -0x7d6c($gp)                      ; GOT[0x10003014] -> unlink
00411a54  jalr      $t9                                 
00411a58  addiu     $a0, $sp, 0x5c                      
00411a5c  lw        $gp, 0x18($sp)                      
00411a60  lw        $t9, -0x7dd0($gp)                      ; GOT[0x10002fb0] -> C_led
00411a64  jalr      $t9                                 
00411a68  move      $a0, $zero                          
00411a6c  lw        $gp, 0x18($sp)                      
00411a70  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411a74  lw        $a1, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411a78  lw        $t9, -0x7f0c($gp)                      ; GOT[0x10002e74] -> buf_to_file
00411a7c  addiu     $a0, $a0, -0x6230                      ; -> "/tmp/action"
00411a80  jalr      $t9                                 
00411a84  addiu     $a1, $a1, -0x603c                      ; -> "ACT_IDLE"
00411a88  lw        $gp, 0x18($sp)                      
00411a8c  b         0x411ae0                            
00411a90  lw        $v0, 0x24($sp)                      
00411a94  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411a98  b         0x411aac                            
00411a9c  addiu     $a0, $a0, -0x61e0                      ; -> "Unsupported Architecture
"
00411aa0  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411aa4  lw        $t9, -0x7fb0($gp)                      ; GOT[0x10002dd0] -> APP_TRACE
00411aa8  addiu     $a0, $a0, -0x61c4                      ; -> "not kernel img
"
00411aac  jalr      $t9                                 
00411ab0  nop                                           
00411ab4  b         0x411ad0                            
00411ab8  lw        $gp, 0x18($sp)                      
00411abc  lw        $a0, -0x7fe4($gp)                      ; GOT[0x10002d9c] -> 0x420000
00411ac0  lw        $t9, -0x7fb0($gp)                      ; GOT[0x10002dd0] -> APP_TRACE
00411ac4  jalr      $t9                                 
00411ac8  addiu     $a0, $a0, -0x6200                      ; -> "Bad Magic Number %x[%x][%x]
"
00411acc  lw        $gp, 0x18($sp)                      
00411ad0  b         0x411a28                            
00411ad4  addiu     $v0, $zero, -2                      
00411ad8  b         0x411a2c                            
00411adc  move      $s3, $zero                          
00411ae0  lw        $ra, 0x16c($sp)                     
00411ae4  lw        $fp, 0x168($sp)                     
00411ae8  lw        $s7, 0x164($sp)                     
00411aec  lw        $s6, 0x160($sp)                     
00411af0  lw        $s5, 0x15c($sp)                     
00411af4  lw        $s4, 0x158($sp)                     
00411af8  lw        $s3, 0x154($sp)                     
00411afc  lw        $s2, 0x150($sp)                     
00411b00  lw        $s1, 0x14c($sp)                     
00411b04  lw        $s0, 0x148($sp)                     
00411b08  jr        $ra                                 
00411b0c  addiu     $sp, $sp, 0x170                     
