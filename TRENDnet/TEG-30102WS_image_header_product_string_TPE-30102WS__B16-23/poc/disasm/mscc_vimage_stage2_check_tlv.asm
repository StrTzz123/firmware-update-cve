
_work/rootfs/usr/bin/switch_app:	file format elf32-mips

Disassembly of section .text:

00632860 <mscc_vimage_stage2_check_tlv>:
  632860: 15 01 1c 3c  	lui	$gp, 0x115
  632864: 80 ff bd 27  	addiu	$sp, $sp, -0x80 
  632868: f0 7a 9c 27  	addiu	$gp, $gp, 0x7af0
  63286c: 14 00 06 24  	addiu	$6, $zero, 0x14
  632870: 78 00 b5 af  	sw	$21, 0x78($sp)
  632874: 25 a8 80 00  	move	$21, $4
  632878: 68 00 b1 af  	sw	$17, 0x68($sp)
  63287c: 25 88 a0 00  	move	$17, $5
  632880: 64 00 b0 af  	sw	$16, 0x64($sp)
  632884: 25 28 80 00  	move	$5, $4
  632888: 28 00 bc af  	sw	$gp, 0x28($sp)
  63288c: 30 00 a4 27  	addiu	$4, $sp, 0x30
  632890: 7c 00 bf af  	sw	$ra, 0x7c($sp)
  632894: 74 00 b4 af  	sw	$20, 0x74($sp)
  632898: 70 00 b3 af  	sw	$19, 0x70($sp)
  63289c: fc e0 99 8f  	lw	$25, -0x1f04($gp)
  6328a0: 09 f8 20 03  	jalr	$25
  6328a4: 6c 00 b2 af  	sw	$18, 0x6c($sp)
  6328a8: 38 00 b0 8f  	lw	$16, 0x38($sp)
  6328ac: 2b 10 30 02  	sltu	$2, $17, $16
  6328b0: 23 00 40 10  	beqz	$2, 0x632940 <mscc_vimage_stage2_check_tlv+0xe0>
  6328b4: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  6328b8: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  6328bc: 25 28 00 00  	move	$5, $zero
  6328c0: 09 f8 20 03  	jalr	$25
  6328c4: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6328c8: 05 00 42 28  	slti	$2, $2, 0x5
  6328cc: 0c 00 40 14  	bnez	$2, 0x632900 <mscc_vimage_stage2_check_tlv+0xa0>
  6328d0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  6328d4: 25 80 00 00  	move	$16, $zero
  6328d8: 7c 00 bf 8f  	lw	$ra, 0x7c($sp)
  6328dc: 25 10 00 02  	move	$2, $16
  6328e0: 78 00 b5 8f  	lw	$21, 0x78($sp)
  6328e4: 74 00 b4 8f  	lw	$20, 0x74($sp)
  6328e8: 70 00 b3 8f  	lw	$19, 0x70($sp)
  6328ec: 6c 00 b2 8f  	lw	$18, 0x6c($sp)
  6328f0: 68 00 b1 8f  	lw	$17, 0x68($sp)
  6328f4: 64 00 b0 8f  	lw	$16, 0x64($sp)
  6328f8: 08 00 e0 03  	jr	$ra
  6328fc: 80 00 bd 27  	addiu	$sp, $sp, 0x80
  632900: bc 00 02 3c  	lui	$2, 0xbc
  632904: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632908: bc 00 07 3c  	lui	$7, 0xbc
  63290c: 1c 00 b1 af  	sw	$17, 0x1c($sp)
  632910: b0 be 42 24  	addiu	$2, $2, -0x4150 
  632914: 18 00 b0 af  	sw	$16, 0x18($sp)
  632918: 24 c0 e7 24  	addiu	$7, $7, -0x3fdc 
  63291c: 14 00 a2 af  	sw	$2, 0x14($sp)
  632920: 5d 02 02 24  	addiu	$2, $zero, 0x25d
  632924: 04 00 06 24  	addiu	$6, $zero, 0x4
  632928: 25 28 00 00  	move	$5, $zero
  63292c: 10 00 a2 af  	sw	$2, 0x10($sp)
  632930: 09 f8 20 03  	jalr	$25
  632934: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632938: e7 ff 00 10  	b	0x6328d8 <mscc_vimage_stage2_check_tlv+0x78>
  63293c: 25 80 00 00  	move	$16, $zero
  632940: b2 a7 02 3c  	lui	$2, 0xa7b2
  632944: 30 00 b1 8f  	lw	$17, 0x30($sp)
  632948: fe 63 42 24  	addiu	$2, $2, 0x63fe
  63294c: 16 00 22 12  	beq	$17, $2, 0x6329a8 <mscc_vimage_stage2_check_tlv+0x148>
  632950: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632954: 25 28 00 00  	move	$5, $zero
  632958: 09 f8 20 03  	jalr	$25
  63295c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632960: 05 00 42 28  	slti	$2, $2, 0x5
  632964: db ff 40 10  	beqz	$2, 0x6328d4 <mscc_vimage_stage2_check_tlv+0x74>
  632968: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  63296c: bc 00 02 3c  	lui	$2, 0xbc
  632970: 18 00 b1 af  	sw	$17, 0x18($sp)
  632974: d8 be 42 24  	addiu	$2, $2, -0x4128 
  632978: 14 00 a2 af  	sw	$2, 0x14($sp)
  63297c: 63 02 02 24  	addiu	$2, $zero, 0x263
  632980: bc 00 07 3c  	lui	$7, 0xbc
  632984: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632988: 04 00 06 24  	addiu	$6, $zero, 0x4
  63298c: 10 00 a2 af  	sw	$2, 0x10($sp)
  632990: 24 c0 e7 24  	addiu	$7, $7, -0x3fdc 
  632994: 25 28 00 00  	move	$5, $zero
  632998: 09 f8 20 03  	jalr	$25
  63299c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6329a0: e5 ff 00 10  	b	0x632938 <mscc_vimage_stage2_check_tlv+0xd8>
  6329a4: 00 00 00 00  	nop
  6329a8: 3c 00 b1 8f  	lw	$17, 0x3c($sp)
  6329ac: ec ff 02 26  	addiu	$2, $16, -0x14 
  6329b0: 2b 10 51 00  	sltu	$2, $2, $17
  6329b4: 1a 00 40 10  	beqz	$2, 0x632a20 <mscc_vimage_stage2_check_tlv+0x1c0>
  6329b8: 34 00 b2 8f  	lw	$18, 0x34($sp)
  6329bc: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  6329c0: 25 28 00 00  	move	$5, $zero
  6329c4: 09 f8 20 03  	jalr	$25
  6329c8: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6329cc: 05 00 42 28  	slti	$2, $2, 0x5
  6329d0: c0 ff 40 10  	beqz	$2, 0x6328d4 <mscc_vimage_stage2_check_tlv+0x74>
  6329d4: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  6329d8: 14 00 02 24  	addiu	$2, $zero, 0x14
  6329dc: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  6329e0: bc 00 07 3c  	lui	$7, 0xbc
  6329e4: 1c 00 b0 af  	sw	$16, 0x1c($sp)
  6329e8: 20 00 a2 af  	sw	$2, 0x20($sp)
  6329ec: bc 00 02 3c  	lui	$2, 0xbc
  6329f0: 24 c0 e7 24  	addiu	$7, $7, -0x3fdc 
  6329f4: 18 00 b1 af  	sw	$17, 0x18($sp)
  6329f8: f0 be 42 24  	addiu	$2, $2, -0x4110 
  6329fc: 04 00 06 24  	addiu	$6, $zero, 0x4
  632a00: 14 00 a2 af  	sw	$2, 0x14($sp)
  632a04: 69 02 02 24  	addiu	$2, $zero, 0x269
  632a08: 25 28 00 00  	move	$5, $zero
  632a0c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632a10: 09 f8 20 03  	jalr	$25
  632a14: 10 00 a2 af  	sw	$2, 0x10($sp)
  632a18: c7 ff 00 10  	b	0x632938 <mscc_vimage_stage2_check_tlv+0xd8>
  632a1c: 00 00 00 00  	nop
  632a20: ff ff 42 26  	addiu	$2, $18, -0x1 
  632a24: 02 00 42 2c  	sltiu	$2, $2, 0x2
  632a28: 0d 00 40 14  	bnez	$2, 0x632a60 <mscc_vimage_stage2_check_tlv+0x200>
  632a2c: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632a30: 25 28 00 00  	move	$5, $zero
  632a34: 09 f8 20 03  	jalr	$25
  632a38: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632a3c: 05 00 42 28  	slti	$2, $2, 0x5
  632a40: a4 ff 40 10  	beqz	$2, 0x6328d4 <mscc_vimage_stage2_check_tlv+0x74>
  632a44: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632a48: bc 00 02 3c  	lui	$2, 0xbc
  632a4c: 18 00 b2 af  	sw	$18, 0x18($sp)
  632a50: 20 bf 42 24  	addiu	$2, $2, -0x40e0 
  632a54: 14 00 a2 af  	sw	$2, 0x14($sp)
  632a58: c9 ff 00 10  	b	0x632980 <mscc_vimage_stage2_check_tlv+0x120>
  632a5c: 6f 02 02 24  	addiu	$2, $zero, 0x26f
  632a60: 14 00 b4 26  	addiu	$20, $21, 0x14
  632a64: 40 00 b2 8f  	lw	$18, 0x40($sp)
  632a68: 02 00 02 24  	addiu	$2, $zero, 0x2
  632a6c: 21 a0 91 02  	addu	$20, $20, $17
  632a70: 23 88 11 02  	subu	$17, $16, $17
  632a74: 76 00 42 12  	beq	$18, $2, 0x632c50 <mscc_vimage_stage2_check_tlv+0x3f0>
  632a78: ec ff 33 26  	addiu	$19, $17, -0x14 
  632a7c: 03 00 02 24  	addiu	$2, $zero, 0x3
  632a80: 40 00 42 12  	beq	$18, $2, 0x632b84 <mscc_vimage_stage2_check_tlv+0x324>
  632a84: 01 00 02 24  	addiu	$2, $zero, 0x1
  632a88: 65 00 42 16  	bne	$18, $2, 0x632c20 <mscc_vimage_stage2_check_tlv+0x3c0>
  632a8c: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632a90: 10 00 02 24  	addiu	$2, $zero, 0x10
  632a94: 4e 00 62 16  	bne	$19, $2, 0x632bd0 <mscc_vimage_stage2_check_tlv+0x370>
  632a98: 25 28 00 00  	move	$5, $zero
  632a9c: f0 ff 10 26  	addiu	$16, $16, -0x10 
  632aa0: 54 00 b5 af  	sw	$21, 0x54($sp)
  632aa4: 01 00 05 24  	addiu	$5, $zero, 0x1
  632aa8: 58 00 b0 af  	sw	$16, 0x58($sp)
  632aac: 44 00 b0 27  	addiu	$16, $sp, 0x44
  632ab0: 54 00 a4 27  	addiu	$4, $sp, 0x54
  632ab4: 14 c3 18 0c  	jal	0x630c50 <vtss_appl_firmware_control_image_upload_set+0x3e4>
  632ab8: 25 30 00 02  	move	$6, $16
  632abc: 08 00 40 10  	beqz	$2, 0x632ae0 <mscc_vimage_stage2_check_tlv+0x280>
  632ac0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632ac4: 80 da 99 8f  	lw	$25, -0x2580($gp)
  632ac8: 10 00 06 24  	addiu	$6, $zero, 0x10
  632acc: 25 28 80 02  	move	$5, $20
  632ad0: 09 f8 20 03  	jalr	$25
  632ad4: 25 20 00 02  	move	$4, $16
  632ad8: 82 00 40 10  	beqz	$2, 0x632ce4 <mscc_vimage_stage2_check_tlv+0x484>
  632adc: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632ae0: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632ae4: 25 28 00 00  	move	$5, $zero
  632ae8: 09 f8 20 03  	jalr	$25
  632aec: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632af0: 09 00 42 28  	slti	$2, $2, 0x9
  632af4: 0e 00 40 10  	beqz	$2, 0x632b30 <mscc_vimage_stage2_check_tlv+0x2d0>
  632af8: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632afc: bc 00 02 3c  	lui	$2, 0xbc
  632b00: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632b04: bc 00 07 3c  	lui	$7, 0xbc
  632b08: 34 bf 42 24  	addiu	$2, $2, -0x40cc 
  632b0c: 10 c0 e7 24  	addiu	$7, $7, -0x3ff0 
  632b10: 14 00 a2 af  	sw	$2, 0x14($sp)
  632b14: 38 02 02 24  	addiu	$2, $zero, 0x238
  632b18: 08 00 06 24  	addiu	$6, $zero, 0x8
  632b1c: 25 28 00 00  	move	$5, $zero
  632b20: 10 00 a2 af  	sw	$2, 0x10($sp)
  632b24: 09 f8 20 03  	jalr	$25
  632b28: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632b2c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632b30: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632b34: 25 28 00 00  	move	$5, $zero
  632b38: 09 f8 20 03  	jalr	$25
  632b3c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632b40: 05 00 42 28  	slti	$2, $2, 0x5
  632b44: 63 ff 40 10  	beqz	$2, 0x6328d4 <mscc_vimage_stage2_check_tlv+0x74>
  632b48: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632b4c: bc 00 02 3c  	lui	$2, 0xbc
  632b50: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632b54: bc 00 07 3c  	lui	$7, 0xbc
  632b58: d4 bf 42 24  	addiu	$2, $2, -0x402c 
  632b5c: 24 c0 e7 24  	addiu	$7, $7, -0x3fdc 
  632b60: 14 00 a2 af  	sw	$2, 0x14($sp)
  632b64: 75 02 02 24  	addiu	$2, $zero, 0x275
  632b68: 04 00 06 24  	addiu	$6, $zero, 0x4
  632b6c: 25 28 00 00  	move	$5, $zero
  632b70: 10 00 a2 af  	sw	$2, 0x10($sp)
  632b74: 09 f8 20 03  	jalr	$25
  632b78: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632b7c: 6e ff 00 10  	b	0x632938 <mscc_vimage_stage2_check_tlv+0xd8>
  632b80: 00 00 00 00  	nop
  632b84: bc 00 12 3c  	lui	$18, 0xbc
  632b88: 9c bb 52 26  	addiu	$18, $18, -0x4464 
  632b8c: ec fe 31 26  	addiu	$17, $17, -0x114 
  632b90: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632b94: 25 28 00 00  	move	$5, $zero
  632b98: 01 03 31 2e  	sltiu	$17, $17, 0x301
  632b9c: 2f 00 20 16  	bnez	$17, 0x632c5c <mscc_vimage_stage2_check_tlv+0x3fc>
  632ba0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632ba4: 09 f8 20 03  	jalr	$25
  632ba8: 00 00 00 00  	nop
  632bac: 09 00 42 28  	slti	$2, $2, 0x9
  632bb0: df ff 40 10  	beqz	$2, 0x632b30 <mscc_vimage_stage2_check_tlv+0x2d0>
  632bb4: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632bb8: bc 00 02 3c  	lui	$2, 0xbc
  632bbc: 18 00 b3 af  	sw	$19, 0x18($sp)
  632bc0: 84 bf 42 24  	addiu	$2, $2, -0x407c 
  632bc4: 14 00 a2 af  	sw	$2, 0x14($sp)
  632bc8: 0b 00 00 10  	b	0x632bf8 <mscc_vimage_stage2_check_tlv+0x398>
  632bcc: 4b 02 02 24  	addiu	$2, $zero, 0x24b
  632bd0: 09 f8 20 03  	jalr	$25
  632bd4: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632bd8: 09 00 42 28  	slti	$2, $2, 0x9
  632bdc: d4 ff 40 10  	beqz	$2, 0x632b30 <mscc_vimage_stage2_check_tlv+0x2d0>
  632be0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632be4: bc 00 02 3c  	lui	$2, 0xbc
  632be8: 18 00 b3 af  	sw	$19, 0x18($sp)
  632bec: 4c bf 42 24  	addiu	$2, $2, -0x40b4 
  632bf0: 14 00 a2 af  	sw	$2, 0x14($sp)
  632bf4: 3a 02 02 24  	addiu	$2, $zero, 0x23a
  632bf8: bc 00 07 3c  	lui	$7, 0xbc
  632bfc: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632c00: 08 00 06 24  	addiu	$6, $zero, 0x8
  632c04: 10 00 a2 af  	sw	$2, 0x10($sp)
  632c08: 10 c0 e7 24  	addiu	$7, $7, -0x3ff0 
  632c0c: 25 28 00 00  	move	$5, $zero
  632c10: 09 f8 20 03  	jalr	$25
  632c14: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632c18: c5 ff 00 10  	b	0x632b30 <mscc_vimage_stage2_check_tlv+0x2d0>
  632c1c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632c20: 25 28 00 00  	move	$5, $zero
  632c24: 09 f8 20 03  	jalr	$25
  632c28: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632c2c: 09 00 42 28  	slti	$2, $2, 0x9
  632c30: bf ff 40 10  	beqz	$2, 0x632b30 <mscc_vimage_stage2_check_tlv+0x2d0>
  632c34: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632c38: bc 00 02 3c  	lui	$2, 0xbc
  632c3c: 18 00 b2 af  	sw	$18, 0x18($sp)
  632c40: 68 bf 42 24  	addiu	$2, $2, -0x4098 
  632c44: 14 00 a2 af  	sw	$2, 0x14($sp)
  632c48: eb ff 00 10  	b	0x632bf8 <mscc_vimage_stage2_check_tlv+0x398>
  632c4c: 45 02 02 24  	addiu	$2, $zero, 0x245
  632c50: bc 00 12 3c  	lui	$18, 0xbc
  632c54: cd ff 00 10  	b	0x632b8c <mscc_vimage_stage2_check_tlv+0x32c>
  632c58: 94 bb 52 26  	addiu	$18, $18, -0x446c 
  632c5c: 09 f8 20 03  	jalr	$25
  632c60: 00 00 00 00  	nop
  632c64: 05 00 42 28  	slti	$2, $2, 0x5
  632c68: 11 00 40 10  	beqz	$2, 0x632cb0 <mscc_vimage_stage2_check_tlv+0x450>
  632c6c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632c70: bc 00 02 3c  	lui	$2, 0xbc
  632c74: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632c78: bc 00 07 3c  	lui	$7, 0xbc
  632c7c: 24 00 b3 af  	sw	$19, 0x24($sp)
  632c80: 9c bf 42 24  	addiu	$2, $2, -0x4064 
  632c84: 20 00 b4 af  	sw	$20, 0x20($sp)
  632c88: 10 c0 e7 24  	addiu	$7, $7, -0x3ff0 
  632c8c: 1c 00 b0 af  	sw	$16, 0x1c($sp)
  632c90: 14 00 a2 af  	sw	$2, 0x14($sp)
  632c94: 50 02 02 24  	addiu	$2, $zero, 0x250
  632c98: 04 00 06 24  	addiu	$6, $zero, 0x4
  632c9c: 18 00 b5 af  	sw	$21, 0x18($sp)
  632ca0: 25 28 00 00  	move	$5, $zero
  632ca4: 10 00 a2 af  	sw	$2, 0x10($sp)
  632ca8: 09 f8 20 03  	jalr	$25
  632cac: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632cb0: 23 80 13 02  	subu	$16, $16, $19
  632cb4: 10 00 b3 af  	sw	$19, 0x10($sp)
  632cb8: 01 00 05 24  	addiu	$5, $zero, 0x1
  632cbc: 44 00 b5 af  	sw	$21, 0x44($sp)
  632cc0: 44 00 a4 27  	addiu	$4, $sp, 0x44
  632cc4: 48 00 b0 af  	sw	$16, 0x48($sp)
  632cc8: 25 38 80 02  	move	$7, $20
  632ccc: d4 c3 18 0c  	jal	0x630f50 <vtss_appl_firmware_control_image_upload_set+0x6e4>
  632cd0: 25 30 40 02  	move	$6, $18
  632cd4: 17 00 40 14  	bnez	$2, 0x632d34 <mscc_vimage_stage2_check_tlv+0x4d4>
  632cd8: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632cdc: 95 ff 00 10  	b	0x632b34 <mscc_vimage_stage2_check_tlv+0x2d4>
  632ce0: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632ce4: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632ce8: 25 28 00 00  	move	$5, $zero
  632cec: 09 f8 20 03  	jalr	$25
  632cf0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632cf4: 05 00 42 28  	slti	$2, $2, 0x5
  632cf8: 0e 00 40 10  	beqz	$2, 0x632d34 <mscc_vimage_stage2_check_tlv+0x4d4>
  632cfc: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632d00: bc 00 02 3c  	lui	$2, 0xbc
  632d04: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632d08: bc 00 07 3c  	lui	$7, 0xbc
  632d0c: 7c bb 42 24  	addiu	$2, $2, -0x4484 
  632d10: 10 c0 e7 24  	addiu	$7, $7, -0x3ff0 
  632d14: 14 00 a2 af  	sw	$2, 0x14($sp)
  632d18: 35 02 02 24  	addiu	$2, $zero, 0x235
  632d1c: 04 00 06 24  	addiu	$6, $zero, 0x4
  632d20: 25 28 00 00  	move	$5, $zero
  632d24: 10 00 a2 af  	sw	$2, 0x10($sp)
  632d28: 09 f8 20 03  	jalr	$25
  632d2c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632d30: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632d34: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  632d38: 25 28 00 00  	move	$5, $zero
  632d3c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632d40: 09 f8 20 03  	jalr	$25
  632d44: 01 00 10 24  	addiu	$16, $zero, 0x1
  632d48: 05 00 42 28  	slti	$2, $2, 0x5
  632d4c: e2 fe 40 10  	beqz	$2, 0x6328d8 <mscc_vimage_stage2_check_tlv+0x78>
  632d50: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  632d54: 3c 00 a2 8f  	lw	$2, 0x3c($sp)
  632d58: bc 00 07 3c  	lui	$7, 0xbc
  632d5c: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  632d60: 04 00 06 24  	addiu	$6, $zero, 0x4
  632d64: 24 c0 e7 24  	addiu	$7, $7, -0x3fdc 
  632d68: 1c 00 a2 af  	sw	$2, 0x1c($sp)
  632d6c: 25 28 00 00  	move	$5, $zero
  632d70: 38 00 a2 8f  	lw	$2, 0x38($sp)
  632d74: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  632d78: 18 00 a2 af  	sw	$2, 0x18($sp)
  632d7c: bc 00 02 3c  	lui	$2, 0xbc
  632d80: f4 bf 42 24  	addiu	$2, $2, -0x400c 
  632d84: 14 00 a2 af  	sw	$2, 0x14($sp)
  632d88: 79 02 02 24  	addiu	$2, $zero, 0x279
  632d8c: 09 f8 20 03  	jalr	$25
  632d90: 10 00 a2 af  	sw	$2, 0x10($sp)
  632d94: d1 fe 00 10  	b	0x6328dc <mscc_vimage_stage2_check_tlv+0x7c>
  632d98: 7c 00 bf 8f  	lw	$ra, 0x7c($sp)
