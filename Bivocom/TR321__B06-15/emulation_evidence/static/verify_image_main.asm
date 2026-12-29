00400670:  27bdff58  addiu    $sp, $sp, -0xa8                     
00400674:  28840002  slti     $a0, $a0, 2                         
00400678:  afbf00a4  sw       $ra, 0xa4($sp)                      
0040067c:  afb100a0  sw       $s1, 0xa0($sp)                      
00400680:  10800008  beqz     $a0, 0x4006a4                       
00400684:  afb0009c  sw       $s0, 0x9c($sp)                      
00400688:  3c040040  lui      $a0, 0x40                           
0040068c:  0c1002c4  jal      0x400b10                              ; <puts@plt>
00400690:  24840a5c  addiu    $a0, $a0, 0xa5c                       ; "Specify an Image file"
00400694:  0c100254  jal      0x400950                            
00400698:  00000000  nop                                          
0040069c:  081001b3  j        0x4006cc                            
004006a0:  00000000  nop                                          
004006a4:  8ca40004  lw       $a0, 4($a1)                         
004006a8:  00a08021  move     $s0, $a1                            
004006ac:  0c1002d4  jal      0x400b50                              ; <open@plt>
004006b0:  00002821  move     $a1, $zero                          
004006b4:  04410007  bgez     $v0, 0x4006d4                       
004006b8:  00408821  move     $s1, $v0                            
004006bc:  3c040040  lui      $a0, 0x40                           
004006c0:  8e050004  lw       $a1, 4($s0)                         
004006c4:  0c1002b8  jal      0x400ae0                              ; <printf@plt>
004006c8:  24840a74  addiu    $a0, $a0, 0xa74                       ; "Fails to open %s\n"
004006cc:  081001d0  j        0x400740                            
004006d0:  24100001  addiu    $s0, $zero, 1                       
004006d4:  00402021  move     $a0, $v0                            
004006d8:  27a50058  addiu    $a1, $sp, 0x58                      
004006dc:  0c1002d0  jal      0x400b40                              ; <read@plt>
004006e0:  24060040  addiu    $a2, $zero, 0x40                    
004006e4:  04410009  bgez     $v0, 0x40070c                       
004006e8:  24060040  addiu    $a2, $zero, 0x40                    
004006ec:  8e050004  lw       $a1, 4($s0)                         
004006f0:  3c040040  lui      $a0, 0x40                           
004006f4:  0c1002b8  jal      0x400ae0                              ; <printf@plt>
004006f8:  24840a88  addiu    $a0, $a0, 0xa88                       ; "Fails to read %s\n"
004006fc:  0c1002d8  jal      0x400b60                              ; <close@plt>
00400700:  02202021  move     $a0, $s1                            
00400704:  081001b3  j        0x4006cc                            
00400708:  00000000  nop                                          
0040070c:  27a40018  addiu    $a0, $sp, 0x18                      
00400710:  0c1002c0  jal      0x400b00                              ; <memcpy@plt>
00400714:  27a50058  addiu    $a1, $sp, 0x58                      
00400718:  3c040040  lui      $a0, 0x40                           
0040071c:  24840a9c  addiu    $a0, $a0, 0xa9c                       ; "Image name is %s\n"
00400720:  0c1002b8  jal      0x400ae0                              ; <printf@plt>
00400724:  27a50038  addiu    $a1, $sp, 0x38                      
00400728:  8e050008  lw       $a1, 8($s0)                         
0040072c:  0c1002cc  jal      0x400b30                              ; <strstr@plt>
00400730:  27a40038  addiu    $a0, $sp, 0x38                      
00400734:  02202021  move     $a0, $s1                            
00400738:  0c1002d8  jal      0x400b60                              ; <close@plt>
0040073c:  2c500001  sltiu    $s0, $v0, 1                         
00400740:  8fbf00a4  lw       $ra, 0xa4($sp)                      
00400744:  02001021  move     $v0, $s0                            
00400748:  8fb100a0  lw       $s1, 0xa0($sp)                      
0040074c:  8fb0009c  lw       $s0, 0x9c($sp)                      
00400750:  03e00008  jr       $ra                                 
00400754:  27bd00a8  addiu    $sp, $sp, 0xa8                      
