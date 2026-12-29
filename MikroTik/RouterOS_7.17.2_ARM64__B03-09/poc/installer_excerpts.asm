; /nova/bin/installer (ARM32, stripped) from routeros-7.17.2-arm64.npk
; sha256 2d53772fdc28609b13cce1146ed28fc9a3abf97a75ea6a601ddeb3e05275a0d1
; verbatim lines of: llvm-objdump -d --no-show-raw-insn installer   (addresses are virtual)
; ---- block A1: main(): argv '-' selects the streaming (netinstall) mode (0x1369c-0x136c8) ----
   1369c:      	ldr	r3, [r11, #-0x1a4]
   136a0:      	ldr	r3, [r3]
   136a4:      	movw	r1, #0xee00
   136a8:      	movt	r1, #0x1
   136ac:      	mov	r0, r3
   136b0:      	bl	0x1274c <strcmp@plt>    @ imm = #-0xf6c
   136b4:      	mov	r3, r0
   136b8:      	cmp	r3, #0
   136bc:      	bne	0x136cc <.text+0x980>   @ imm = #0x8
   136c0:      	mov	r3, #1
   136c4:      	strb	r3, [r11, #-0x25]
   136c8:      	b	0x13bbc <.text+0xe70>   @ imm = #0x4ec
; ---- block A2: main(): without '-' -> boot-time staging function 0x1d990 (0x13f98-0x13ff4) ----
   13f98:      	ldr	r3, [r11, #-0x2c]
   13f9c:      	cmp	r3, #0
   13fa0:      	bne	0x13fac <.text+0x1260>  @ imm = #0x4
   13fa4:      	mov	r3, #1
   13fa8:      	str	r3, [r11, #-0x2c]
   13fac:      	ldr	r3, [r11, #-0x30]
   13fb0:      	cmp	r3, #0
   13fb4:      	bne	0x13fc0 <.text+0x1274>  @ imm = #0x4
   13fb8:      	mvn	r3, #0
   13fbc:      	str	r3, [r11, #-0x30]
   13fc0:      	ldr	r3, [r11, #-0x2c]
   13fc4:      	cmp	r3, #0
   13fc8:      	beq	0x13fd8 <.text+0x128c>  @ imm = #0x8
   13fcc:      	ldr	r3, [r11, #-0x34]
   13fd0:      	orr	r3, r3, #1
   13fd4:      	str	r3, [r11, #-0x34]
   13fd8:      	sub	r0, r11, #200
   13fdc:      	sub	r2, r11, #192
   13fe0:      	ldr	r3, [r11, #-0x30]
   13fe4:      	str	r3, [sp]
   13fe8:      	ldr	r3, [r11, #-0x34]
   13fec:      	ldr	r1, [r11, #-0x48]
   13ff0:      	bl	0x1d990 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x68b4> @ imm = #0x9998
   13ff4:      	mov	r2, #0
; ---- block B: 0x1d990: loop over scanned .npk files -> open -> full parser/verifier 0x1c600 (0x1db0c-0x1dcac) ----
   1db0c:      	ldr	r3, [sp, #0x28]
   1db10:      	str	r3, [sp, #0x14]
   1db14:      	ldr	r10, [r3]
   1db18:      	ldr	r3, [sp, #0x14]
   1db1c:      	cmp	r10, r3
   1db20:      	bne	0x1dc30 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6b54> @ imm = #0x108
   1db24:      	add	r0, sp, #48
   1db28:      	mov	r6, #0
   1db2c:      	bl	0x12950 <_ZN9list_baseC2Ev@plt> @ imm = #-0xb1e4
   1db30:      	ldr	r3, [sp, #0x48]
   1db34:      	str	r3, [sp, #0x34]
   1db38:      	ldr	r5, [sp, #0x34]
   1db3c:      	add	r3, sp, #68
   1db40:      	cmp	r5, r3
   1db44:      	bne	0x1df30 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6e54> @ imm = #0x3e4
   1db48:      	add	r2, sp, #48
   1db4c:      	mov	r3, #1
   1db50:      	mov	r1, r8
   1db54:      	mov	r0, r4
   1db58:      	bl	0x1a11c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x3040> @ imm = #-0x3a44
   1db5c:      	ldrd	r2, r3, [r4, #4]
   1db60:      	cmp	r2, r3
   1db64:      	bne	0x1e05c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6f80> @ imm = #0x4f0
   1db68:      	ldr	r1, [pc, #0x544]        @ 0x1e0b4 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6fd8>
   1db6c:      	mov	r0, r4
   1db70:      	bl	0x1766c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x590> @ imm = #-0x650c
   1db74:      	mov	r0, r8
   1db78:      	bl	0x169c0 <_Z14set_node_destrI6stringEvP14tree_node_base+0x3d4> @ imm = #-0x71c0
   1db7c:      	mov	r3, #0
   1db80:      	str	r3, [r7]
   1db84:      	str	r3, [r7, #0x4]
   1db88:      	b	0x1e050 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6f74> @ imm = #0x4c0
   1db8c:      	ldr	r10, [r2, r5, lsl #2]
   1db90:      	ldrb	r3, [r10, #0x75]
   1db94:      	cmp	r3, #0
   1db98:      	beq	0x1dbcc <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6af0> @ imm = #0x2c
   1db9c:      	add	r1, r10, #4
   1dba0:      	add	r0, sp, #168
   1dba4:      	bl	0x12bb4 <_ZN6stringC1ERKS_@plt> @ imm = #-0xaff8
   1dba8:      	ldrb	r3, [r10, #0x74]
   1dbac:      	add	r0, sp, #216
   1dbb0:      	strb	r3, [sp, #0xac]
   1dbb4:      	add	r2, sp, #168
   1dbb8:      	mov	r3, r6
   1dbbc:      	add	r1, sp, #92
   1dbc0:      	bl	0x12728 <_ZN9tree_base13insert_uniqueEPvPFP14tree_node_baseS0_E@plt> @ imm = #-0xb4a0
   1dbc4:      	add	r0, sp, #168
   1dbc8:      	bl	0x129d4 <_ZN6string7freeptrEv@plt> @ imm = #-0xb1fc
   1dbcc:      	add	r5, r5, #1
   1dbd0:      	b	0x1dac8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x69ec> @ imm = #-0x110
   1dbd4:      	ldr	r2, [r2, r10, lsl #2]
   1dbd8:      	lsl	r6, r10, #2
   1dbdc:      	ldrb	r5, [r2, #0x74]
   1dbe0:      	cmp	r5, #0
   1dbe4:      	beq	0x1dbf0 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6b14> @ imm = #0x4
   1dbe8:      	add	r10, r10, #1
   1dbec:      	b	0x1dae4 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6a08> @ imm = #-0x110
   1dbf0:      	add	r2, r2, #4
   1dbf4:      	add	r1, sp, #64
   1dbf8:      	add	r0, sp, #216
   1dbfc:      	bl	0x170a8 <_Z14set_node_destrI6stringEvP14tree_node_base+0xabc> @ imm = #-0x6b5c
   1dc00:      	ldr	r3, [r4, #0x4]
   1dc04:      	ldr	r3, [r3, r6]
   1dc08:      	ldrd	r2, r3, [r3, #48]
   1dc0c:      	sub	r3, r3, r2
   1dc10:      	cmp	r5, r3, asr #4
   1dc14:      	bhs	0x1dbe8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6b0c> @ imm = #-0x34
   1dc18:      	add	r2, r2, r5, lsl #4
   1dc1c:      	add	r1, sp, #64
   1dc20:      	add	r0, sp, #216
   1dc24:      	add	r5, r5, #1
   1dc28:      	bl	0x170a8 <_Z14set_node_destrI6stringEvP14tree_node_base+0xabc> @ imm = #-0x6b88
   1dc2c:      	b	0x1dc00 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6b24> @ imm = #-0x34
   1dc30:      	ldr	r5, [r10, #0x8]
   1dc34:      	add	r0, sp, #168
   1dc38:      	mov	r2, #0
   1dc3c:      	mov	r6, #0
   1dc40:      	ldr	r1, [r5, #0x48]
   1dc44:      	add	r1, r1, #4
   1dc48:      	bl	0x12818 <_ZN8ifstreamC1EPKcj@plt> @ imm = #-0xb438
   1dc4c:      	ldr	r3, [sp, #0xb0]
   1dc50:      	strb	r6, [sp, #0x27]
   1dc54:      	cmn	r3, #1
   1dc58:      	bne	0x1dc6c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6b90> @ imm = #0xc
   1dc5c:      	add	r0, sp, #168
   1dc60:      	bl	0x12a10 <_ZN8ifstreamD1Ev@plt> @ imm = #-0xb258
   1dc64:      	ldr	r10, [r10]
   1dc68:      	b	0x1db18 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6a3c> @ imm = #-0x158
   1dc6c:      	add	r3, sp, #39
   1dc70:      	add	r2, sp, #168
   1dc74:      	mov	r1, r8
   1dc78:      	str	r3, [sp, #0xc]
   1dc7c:      	mov	r0, r4
   1dc80:      	add	r3, sp, #92
   1dc84:      	str	r6, [sp, #0x8]
   1dc88:      	str	r3, [sp]
   1dc8c:      	mov	r3, r9
   1dc90:      	str	r6, [sp, #0x4]
   1dc94:      	bl	0x1c600 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x5524> @ imm = #-0x169c
   1dc98:      	str	r0, [sp, #0x18]
   1dc9c:      	add	r0, sp, #168
   1dca0:      	bl	0x12824 <_ZN8ifstream5closeEv@plt> @ imm = #-0xb484
   1dca4:      	ldr	r3, [sp, #0x18]
   1dca8:      	cmp	r3, #0
   1dcac:      	beq	0x1dd00 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6c24> @ imm = #0x4c
; ---- block C1: 0x1b510: TLV type 9 -> digest -> eddsa::verify (0x1bb18) (0x1b9ac-0x1bb24) ----
   1b9ac:      	ldrb	r3, [r8, #0x18c]
   1b9b0:      	cmp	r3, #0
   1b9b4:      	beq	0x1b9f0 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4914> @ imm = #0x34
   1b9b8:      	ldr	r0, [r8, #0x188]
   1b9bc:      	add	r7, r8, #404
   1b9c0:      	mov	r1, r7
   1b9c4:      	ldr	r3, [r0]
   1b9c8:      	ldr	r3, [r3, #0x18]
   1b9cc:      	blx	r3
   1b9d0:      	mov	r3, #1
   1b9d4:      	strb	r3, [r8, #0x18d]
   1b9d8:      	ldr	r3, [r8, #0x28]
   1b9dc:      	cmp	r3, #131
   1b9e0:      	bhi	0x1ba88 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x49ac> @ imm = #0xa0
   1b9e4:      	cmp	r3, #67
   1b9e8:      	movhi	r9, #68
   1b9ec:      	bhi	0x1ba8c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x49b0> @ imm = #0x98
   1b9f0:      	mov	r0, r4
   1b9f4:      	bl	0x17770 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x694> @ imm = #-0x428c
   1b9f8:      	b	0x1b578 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x449c> @ imm = #-0x488
   1b9fc:      	ldr	r1, [sp, #0x1c]
   1ba00:      	mov	r0, r4
   1ba04:      	bl	0x18bb8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x1adc> @ imm = #-0x2e54
   1ba08:      	cmp	r0, #0
   1ba0c:      	bne	0x1b8cc <_Z15set_node_constrI6stringEP14tree_node_basePv+0x47f0> @ imm = #-0x148
   1ba10:      	b	0x1b570 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4494> @ imm = #-0x4a8
   1ba14:      	mov	r0, r5
   1ba18:      	bl	0x15200 <.text+0x24b4>  @ imm = #-0x6820
   1ba1c:      	mov	r7, r0
   1ba20:      	cmp	r7, #0
   1ba24:      	bne	0x1ba34 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4958> @ imm = #0x8
   1ba28:      	mov	r0, r5
   1ba2c:      	bl	0x167f4 <_Z14set_node_destrI6stringEvP14tree_node_base+0x208> @ imm = #-0x5240
   1ba30:      	b	0x1b8d8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x47fc> @ imm = #-0x160
   1ba34:      	mov	r1, r5
   1ba38:      	mov	r0, r4
   1ba3c:      	bl	0x17550 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x474> @ imm = #-0x44f4
   1ba40:      	cmp	r7, #4096
   1ba44:      	movlo	r8, r7
   1ba48:      	mov	r0, r5
   1ba4c:      	movhs	r8, #4096
   1ba50:      	mov	r2, #1
   1ba54:      	mov	r1, r8
   1ba58:      	sub	r7, r7, r8
   1ba5c:      	bl	0x1283c <_ZN7istream5seekgEjj@plt> @ imm = #-0x9228
   1ba60:      	b	0x1ba20 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4944> @ imm = #-0x48
   1ba64:      	ldr	r1, [sp, #0x1c]
   1ba68:      	mov	r2, r5
   1ba6c:      	mov	r0, r4
   1ba70:      	bl	0x1acb0 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x3bd4> @ imm = #-0xdc8
   1ba74:      	cmp	r0, #0
   1ba78:      	bne	0x1b900 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4824> @ imm = #-0x180
   1ba7c:      	b	0x1b570 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4494> @ imm = #-0x514
   1ba80:      	mov	r3, #1
   1ba84:      	b	0x1b98c <_Z15set_node_constrI6stringEP14tree_node_basePv+0x48b0> @ imm = #-0x100
   1ba88:      	mov	r9, #132
   1ba8c:      	ldr	r0, [r8, #0x1c]
   1ba90:      	mov	r2, r9
   1ba94:      	add	r1, sp, #840
   1ba98:      	bl	0x14efc <.text+0x21b0>  @ imm = #-0x6ba4
   1ba9c:      	cmp	r9, r0
   1baa0:      	bne	0x1b9f0 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4914> @ imm = #-0xb8
   1baa4:      	ldr	r0, [r8, #0x2c]
   1baa8:      	cmp	r0, #0
   1baac:      	beq	0x1babc <_Z15set_node_constrI6stringEP14tree_node_basePv+0x49e0> @ imm = #0x8
   1bab0:      	mov	r2, r9
   1bab4:      	add	r1, sp, #840
   1bab8:      	bl	0x162bc <.text+0x3570>  @ imm = #-0x5804
   1babc:      	ldr	r3, [r8, #0x28]
   1bac0:      	cmp	r9, #132
   1bac4:      	sub	r3, r3, r9
   1bac8:      	str	r3, [r8, #0x28]
   1bacc:      	bne	0x1bb24 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4a48> @ imm = #0x50
   1bad0:      	ldr	r3, [pc, #0xaf0]        @ 0x1c5c8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x54ec>
   1bad4:      	mov	r2, r7
   1bad8:      	str	r3, [sp, #0x2d0]
   1badc:      	add	r3, r3, #32
   1bae0:      	str	r3, [sp, #0x2d4]
   1bae4:      	add	r3, r8, #436
   1bae8:      	str	r3, [sp, #0x25c]
   1baec:      	add	r3, sp, #908
   1baf0:      	str	r3, [sp, #0x1e0]
   1baf4:      	ldr	r0, [sp, #0x1e0]
   1baf8:      	add	r3, sp, #972
   1bafc:      	mov	r1, r3
   1bb00:      	str	r3, [sp, #0x1e4]
   1bb04:      	stm	sp, {r0, r1}
   1bb08:      	ldr	r3, [sp, #0x25c]
   1bb0c:      	ldr	r1, [sp, #0x2d4]
   1bb10:      	ldr	r0, [pc, #0xab0]        @ 0x1c5c8 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x54ec>
   1bb14:      	str	r7, [sp, #0x258]
   1bb18:      	bl	0x12800 <_ZN5eddsa6verifyEN4asn14blobES1_S1_@plt> @ imm = #-0x9320
   1bb1c:      	cmp	r0, #0
   1bb20:      	bne	0x1c3e0 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x5304> @ imm = #0x8b8
   1bb24:      	mov	r1, r7
; ---- block C2: 0x1b510: verification failed -> 'broken package' -> return 0 (0x1b9f0-0x1b9f8) ----
   1b9f0:      	mov	r0, r4
   1b9f4:      	bl	0x17770 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x694> @ imm = #-0x428c
   1b9f8:      	b	0x1b578 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x449c> @ imm = #-0x488
; ---- block D1: 0x1c600: 0x1b510 result 0 -> return failure (1) (0x1cbb8-0x1cbc4) ----
   1cbb8:      	bl	0x1b510 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x4434> @ imm = #-0x16b0
   1cbbc:      	clz	r4, r0
   1cbc0:      	lsr	r4, r4, #5
   1cbc4:      	b	0x1c768 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x568c> @ imm = #-0x464
; ---- block D2: 0x1d990: non-zero result -> package list emptied, staging aborted (0x1dca4-0x1dcc4) ----
   1dca4:      	ldr	r3, [sp, #0x18]
   1dca8:      	cmp	r3, #0
   1dcac:      	beq	0x1dd00 <_Z15set_node_constrI6stringEP14tree_node_basePv+0x6c24> @ imm = #0x4c
   1dcb0:      	mov	r0, r8
   1dcb4:      	bl	0x169c0 <_Z14set_node_destrI6stringEvP14tree_node_base+0x3d4> @ imm = #-0x72fc
   1dcb8:      	add	r0, sp, #168
   1dcbc:      	str	r6, [r7]
   1dcc0:      	str	r6, [r7, #0x4]
   1dcc4:      	bl	0x12a10 <_ZN8ifstreamD1Ev@plt> @ imm = #-0xb2bc
; ---- block E: 0x1ccd0: metadata pre-scan TLV stop-set (no type 9) (0x1cefc-0x1cfb8) ----
   1cefc:      	mov	r3, #18
   1cf00:      	str	r3, [sp, #0x28]
   1cf04:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x6484
   1cf08:      	add	r1, sp, #40
   1cf0c:      	add	r0, sp, #104
   1cf10:      	mov	r3, #1
   1cf14:      	str	r3, [sp, #0x28]
   1cf18:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x6498
   1cf1c:      	add	r1, sp, #40
   1cf20:      	add	r0, sp, #104
   1cf24:      	mov	r3, #24
   1cf28:      	str	r3, [sp, #0x28]
   1cf2c:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x64ac
   1cf30:      	add	r1, sp, #40
   1cf34:      	add	r0, sp, #104
   1cf38:      	mov	r3, #16
   1cf3c:      	str	r3, [sp, #0x28]
   1cf40:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x64c0
   1cf44:      	add	r1, sp, #40
   1cf48:      	add	r0, sp, #104
   1cf4c:      	mov	r3, #2
   1cf50:      	str	r3, [sp, #0x28]
   1cf54:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x64d4
   1cf58:      	add	r1, sp, #40
   1cf5c:      	add	r0, sp, #104
   1cf60:      	mov	r3, #23
   1cf64:      	str	r3, [sp, #0x28]
   1cf68:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x64e8
   1cf6c:      	add	r1, sp, #40
   1cf70:      	add	r0, sp, #104
   1cf74:      	mov	r3, #3
   1cf78:      	str	r3, [sp, #0x28]
   1cf7c:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x64fc
   1cf80:      	add	r1, sp, #40
   1cf84:      	add	r0, sp, #104
   1cf88:      	mov	r3, #19
   1cf8c:      	str	r3, [sp, #0x28]
   1cf90:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x6510
   1cf94:      	add	r1, sp, #40
   1cf98:      	add	r0, sp, #104
   1cf9c:      	mov	r3, #17
   1cfa0:      	str	r3, [sp, #0x28]
   1cfa4:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x6524
   1cfa8:      	add	r1, sp, #40
   1cfac:      	add	r0, sp, #104
   1cfb0:      	mov	r3, #21
   1cfb4:      	str	r3, [sp, #0x28]
   1cfb8:      	bl	0x16a88 <_Z14set_node_destrI6stringEvP14tree_node_base+0x49c> @ imm = #-0x6538
