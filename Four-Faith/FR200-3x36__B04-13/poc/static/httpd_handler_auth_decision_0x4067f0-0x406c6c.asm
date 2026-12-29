004067f0  bnez      $v0, 0x40680c                       
004067f4  lw        $gp, 0x28($sp)                      
004067f8  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004067fc  b         0x40680c                            
00406800  addiu     $s2, $v0, 0x3224                       ; -> "index.asp"
00406804  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406808  addiu     $s2, $v0, 0x5820                       ; -> "index.html"
0040680c  lw        $t9, -0x7f5c($gp)                      ; GOT[0x10002e24] -> strchr
00406810  move      $a0, $s2                            
00406814  jalr      $t9                                 
00406818  addiu     $a1, $zero, 0x3f                    
0040681c  move      $s7, $v0                            
00406820  beqz      $v0, 0x406864                       
00406824  lw        $gp, 0x28($sp)                      
00406828  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
0040682c  lw        $t9, -0x7d3c($gp)                      ; GOT[0x10003044] -> strstr
00406830  addiu     $a1, $a1, 0x582c                       ; -> "?acltable="
00406834  jalr      $t9                                 
00406838  move      $a0, $v0                            
0040683c  beqz      $v0, 0x40685c                       
00406840  lw        $gp, 0x28($sp)                      
00406844  lw        $a0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406848  lw        $t9, -0x7d28($gp)                      ; GOT[0x10003058] -> nvram_set
0040684c  addiu     $a0, $a0, 0x5838                       ; -> "acl_table_query"
00406850  jalr      $t9                                 
00406854  addiu     $a1, $v0, 0xa                       
00406858  lw        $gp, 0x28($sp)                      
0040685c  sb        $zero, ($s7)                        
00406860  addiu     $s7, $s7, 1                         
00406864  lw        $s1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406868  lw        $s0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
0040686c  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
00406870  addiu     $a0, $s1, 0x5848                       ; -> "http_username"
00406874  jalr      $t9                                 
00406878  addiu     $a1, $s0, 0x5858                       ; -> "bJz7PcC1rCRJQ"
0040687c  beqz      $v0, 0x4068a0                       
00406880  lw        $gp, 0x28($sp)                      
00406884  lw        $a0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406888  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
0040688c  addiu     $a0, $a0, 0x5868                       ; -> "http_passwd"
00406890  jalr      $t9                                 
00406894  addiu     $a1, $s0, 0x5858                       ; -> "bJz7PcC1rCRJQ"
00406898  bnez      $v0, 0x4068dc                       
0040689c  lw        $gp, 0x28($sp)                      
004068a0  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004068a4  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
004068a8  addiu     $a0, $s1, 0x5848                       ; -> "http_username"
004068ac  jalr      $t9                                 
004068b0  addiu     $a1, $a1, 0x50d4                    
004068b4  bnez      $v0, 0x4068dc                       
004068b8  lw        $gp, 0x28($sp)                      
004068bc  lw        $a0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004068c0  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004068c4  lw        $t9, -0x7c58($gp)                      ; GOT[0x10003128] -> nvram_match
004068c8  addiu     $a0, $a0, 0x5868                       ; -> "http_passwd"
004068cc  jalr      $t9                                 
004068d0  addiu     $a1, $a1, 0x5874                       ; -> "admin"
004068d4  beqz      $v0, 0x406a38                       
004068d8  lw        $gp, 0x28($sp)                      
004068dc  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004068e0  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
004068e4  addiu     $a1, $a1, 0x587c                       ; -> "hanweida.htm"
004068e8  jalr      $t9                                 
004068ec  move      $a0, $s2                            
004068f0  bnez      $v0, 0x406a38                       
004068f4  lw        $gp, 0x28($sp)                      
004068f8  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004068fc  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406900  addiu     $a1, $a1, 0x588c                       ; -> "welcome.html"
00406904  jalr      $t9                                 
00406908  move      $a0, $s2                            
0040690c  bnez      $v0, 0x406a38                       
00406910  lw        $gp, 0x28($sp)                      
00406914  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406918  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
0040691c  addiu     $a1, $a1, 0x589c                       ; -> "register.asp"
00406920  jalr      $t9                                 
00406924  move      $a0, $s2                            
00406928  bnez      $v0, 0x406a38                       
0040692c  lw        $gp, 0x28($sp)                      
00406930  lw        $s0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406934  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406938  move      $a0, $s2                            
0040693c  jalr      $t9                                 
00406940  addiu     $a1, $s0, 0x33d0                       ; -> "top.asp"
00406944  bnez      $v0, 0x406a38                       
00406948  lw        $gp, 0x28($sp)                      
0040694c  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406950  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406954  addiu     $a1, $a1, 0x58ac                       ; -> "vsp.html"
00406958  jalr      $t9                                 
0040695c  move      $a0, $s2                            
00406960  bnez      $v0, 0x406a38                       
00406964  lw        $gp, 0x28($sp)                      
00406968  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
0040696c  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406970  addiu     $a1, $a1, 0x2ce4                       ; -> ".asp"
00406974  jalr      $t9                                 
00406978  move      $a0, $s2                            
0040697c  beqz      $v0, 0x40699c                       
00406980  lw        $gp, 0x28($sp)                      
00406984  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406988  addiu     $a1, $s0, 0x33d0                       ; -> "top.asp"
0040698c  jalr      $t9                                 
00406990  move      $a0, $s2                            
00406994  beqz      $v0, 0x406a28                       
00406998  lw        $gp, 0x28($sp)                      
0040699c  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004069a0  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
004069a4  addiu     $a1, $a1, 0x5884                       ; -> ".htm"
004069a8  jalr      $t9                                 
004069ac  move      $a0, $s2                            
004069b0  beqz      $v0, 0x4069d4                       
004069b4  lw        $gp, 0x28($sp)                      
004069b8  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004069bc  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
004069c0  addiu     $a1, $a1, 0x58b8                       ; -> "About.htm"
004069c4  jalr      $t9                                 
004069c8  move      $a0, $s2                            
004069cc  beqz      $v0, 0x406a28                       
004069d0  lw        $gp, 0x28($sp)                      
004069d4  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004069d8  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
004069dc  addiu     $a1, $a1, 0x57e0                       ; -> ".html"
004069e0  jalr      $t9                                 
004069e4  move      $a0, $s2                            
004069e8  beqz      $v0, 0x406a9c                       
004069ec  lw        $gp, 0x28($sp)                      
004069f0  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
004069f4  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
004069f8  addiu     $a1, $a1, 0x5820                       ; -> "index.html"
004069fc  jalr      $t9                                 
00406a00  move      $a0, $s2                            
00406a04  bnez      $v0, 0x406a9c                       
00406a08  lw        $gp, 0x28($sp)                      
00406a0c  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a10  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406a14  addiu     $a1, $a1, 0x33d0                       ; -> "top.asp"
00406a18  jalr      $t9                                 
00406a1c  move      $a0, $s2                            
00406a20  bnez      $v0, 0x406a9c                       
00406a24  lw        $gp, 0x28($sp)                      
00406a28  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a2c  addiu     $s5, $zero, 1                       
00406a30  b         0x406aa0                            
00406a34  addiu     $s2, $v0, 0x318c                       ; -> "changepass.asp"
00406a38  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a3c  lw        $t9, -0x7dec($gp)                      ; GOT[0x10002f94] -> endswith
00406a40  addiu     $a1, $a1, 0x318c                       ; -> "changepass.asp"
00406a44  jalr      $t9                                 
00406a48  move      $a0, $s2                            
00406a4c  bnez      $v0, 0x406a5c                       
00406a50  lw        $gp, 0x28($sp)                      
00406a54  b         0x406aa0                            
00406a58  move      $s5, $zero                          
00406a5c  lw        $a0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a60  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a64  lw        $t9, -0x7c5c($gp)                      ; GOT[0x10003124] -> nvram_invmatch
00406a68  addiu     $a0, $a0, 0x57d0                       ; -> "status_auth"
00406a6c  jalr      $t9                                 
00406a70  addiu     $a1, $a1, 0x6880                    
00406a74  beqz      $v0, 0x406a8c                       
00406a78  lw        $gp, 0x28($sp)                      
00406a7c  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a80  move      $s5, $zero                          
00406a84  b         0x406aa0                            
00406a88  addiu     $s2, $v0, 0x3408                       ; -> "Info.htm"
00406a8c  lw        $v0, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406a90  move      $s5, $zero                          
00406a94  b         0x406aa0                            
00406a98  addiu     $s2, $v0, 0x3224                       ; -> "index.asp"
00406a9c  addiu     $s5, $zero, 1                       
00406aa0  lw        $v0, 0x29b4($sp)                    
00406aa4  beqz      $v0, 0x406b34                       
00406aa8  lw        $s0, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
00406aac  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406ab0  lw        $t9, -0x7d14($gp)                      ; GOT[0x1000306c] -> 0x4041d8
00406ab4  lw        $a0, 0x32b8($s0)                    
00406ab8  jalr      $t9                                 
00406abc  addiu     $a1, $a1, 0x6880                    
00406ac0  lw        $gp, 0x28($sp)                      
00406ac4  lw        $t9, -0x7f00($gp)                      ; GOT[0x10002e80] -> 0x403f10
00406ac8  jalr      $t9                                 
00406acc  lw        $a0, 0x32b8($s0)                    
00406ad0  b         0x4070dc                            
00406ad4  lw        $gp, 0x28($sp)                      
00406ad8  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406adc  lw        $a3, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406ae0  addiu     $a1, $a1, 0x56c0                       ; -> "Bad Request"
00406ae4  b         0x406178                            
00406ae8  addiu     $a3, $a3, 0x5804                       ; -> "Cross Site Action detected!"
00406aec  lw        $v0, -0x7d98($gp)                      ; GOT[0x10002fe8] -> 0x100032b4
00406af0  lw        $t9, -0x7f74($gp)                      ; GOT[0x10002e0c] -> 0x4052b0
00406af4  lw        $a0, -0x7b8c($gp)                      ; GOT[0x100031f4] -> 0x10004968
00406af8  jalr      $t9                                 
00406afc  sw        $zero, ($v0)                        
00406b00  b         0x4070dc                            
00406b04  lw        $gp, 0x28($sp)                      
00406b08  lw        $a0, -0x7b8c($gp)                      ; GOT[0x100031f4] -> 0x10004968
00406b0c  jalr      $t9                                 
00406b10  nop                                           
00406b14  lw        $gp, 0x28($sp)                      
00406b18  b         0x4070dc                            
00406b1c  sw        $zero, ($s0)                        
00406b20  move      $a0, $s4                            
00406b24  lw        $a2, 0x32b8($v0)                    
00406b28  move      $a1, $s2                            
00406b2c  b         0x4071d0                            
00406b30  move      $a3, $s7                            
00406b34  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406b38  lw        $t9, -0x7d58($gp)                      ; GOT[0x10003028] -> strncmp
00406b3c  addiu     $a1, $a1, 0x58c4                       ; -> "tmp/sd"
00406b40  move      $a0, $s2                            
00406b44  jalr      $t9                                 
00406b48  addiu     $a2, $zero, 6                       
00406b4c  bnez      $v0, 0x406ba0                       
00406b50  lw        $gp, 0x28($sp)                      
00406b54  lw        $t9, -0x7de8($gp)                      ; GOT[0x10002f98] -> memset
00406b58  addiu     $s0, $sp, 0xec                      
00406b5c  move      $a1, $zero                          
00406b60  addiu     $a2, $zero, 0x80                    
00406b64  jalr      $t9                                 
00406b68  move      $a0, $s0                            
00406b6c  lw        $gp, 0x28($sp)                      
00406b70  move      $a0, $s0                            
00406b74  lw        $a1, -0x7fdc($gp)                      ; GOT[0x10002da4] -> 0x410000
00406b78  lw        $t9, -0x7e50($gp)                      ; GOT[0x10002f30] -> sprintf
00406b7c  addiu     $a1, $a1, 0x58cc                       ; -> "/%s"
00406b80  jalr      $t9                                 
00406b84  move      $a2, $s2                            
00406b88  lw        $gp, 0x28($sp)                      
00406b8c  move      $a0, $s2                            
00406b90  lw        $t9, -0x7b4c($gp)                      ; GOT[0x10003234] -> strcpy
00406b94  jalr      $t9                                 
00406b98  move      $a1, $s0                            
00406b9c  lw        $gp, 0x28($sp)                      
00406ba0  b         0x4070d0                            
00406ba4  lw        $s4, -0x7c80($gp)                      ; GOT[0x10003100] -> 0x10001a5c
00406ba8  move      $s0, $a0                            
00406bac  lw        $t9, -0x7f5c($gp)                      ; GOT[0x10002e24] -> strchr
00406bb0  move      $a0, $s0                            
00406bb4  jalr      $t9                                 
00406bb8  addiu     $a1, $zero, 0x7c                    
00406bbc  lw        $gp, 0x28($sp)                      
00406bc0  move      $s1, $v0                            
00406bc4  bnez      $v0, 0x406bfc                       
00406bc8  lw        $s3, -0x7fe0($gp)                      ; GOT[0x10002da0] -> 0x400000
00406bcc  lw        $t9, -0x7f4c($gp)                      ; GOT[0x10002e34] -> strlen
00406bd0  jalr      $t9                                 
00406bd4  move      $a0, $s0                            
00406bd8  move      $a1, $v0                            
00406bdc  move      $a0, $s0                            
00406be0  addiu     $t9, $s3, 0x477c                    
00406be4  jalr      $t9                                 
00406be8  move      $a2, $s2                            
00406bec  beqz      $v0, 0x407094                       
00406bf0  lw        $gp, 0x28($sp)                      
00406bf4  b         0x406c20                            
00406bf8  nop                                           
00406bfc  move      $a0, $s0                            
00406c00  addiu     $t9, $s3, 0x477c                    
00406c04  subu      $a1, $v0, $s0                       
00406c08  jalr      $t9                                 
00406c0c  move      $a2, $s2                            
00406c10  bnez      $v0, 0x406c20                       
00406c14  lw        $gp, 0x28($sp)                      
00406c18  b         0x406bac                            
00406c1c  addiu     $s0, $s1, 1                         
00406c20  bnez      $s5, 0x406c70                       
00406c24  lw        $s0, -0x7ed4($gp)                      ; GOT[0x10002eac] -> 0x10003248
00406c28  lw        $t9, 0x14($s4)                      
00406c2c  beqz      $t9, 0x406c70                       
00406c30  lw        $v0, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
00406c34  lw        $a1, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
00406c38  lw        $a0, 0x32b8($v0)                    
00406c3c  lw        $v0, -0x7fe0($gp)                      ; GOT[0x10002da0] -> 0x400000
00406c40  lw        $a2, -0x7fe8($gp)                      ; GOT[0x10002d98] -> 0x10000000
00406c44  lw        $v1, 0x29ac($sp)                    
00406c48  lw        $a3, -0x7b8c($gp)                      ; GOT[0x100031f4] -> 0x10004968
00406c4c  addiu     $v0, $v0, 0x48cc                    
00406c50  sw        $v1, 0x10($sp)                      
00406c54  sw        $v0, 0x14($sp)                      
00406c58  addiu     $a1, $a1, 0x46d8                    
00406c5c  jalr      $t9                                 
00406c60  addiu     $a2, $a2, 0x4718                    
00406c64  beqz      $v0, 0x406aec                       
00406c68  lw        $gp, 0x28($sp)                      
00406c6c  lw        $s0, -0x7ed4($gp)                      ; GOT[0x10002eac] -> 0x10003248
