# llvm-objdump -d switch_app (TRENDnet TEG-30102WS 1.00.21, app layer, /usr/bin/switch_app, sha256 e3834bc81fc9c0bee53bdb1e5322360139e54b6d6558a0b550018c8a01959e9d)
# .text is the main executable (non-PIE, base 0x400000); symbol names are dynsym names,
# '+0x..' offsets after a dynsym name are llvm's nearest-symbol output for local (stripped) functions.

_work/rootfs/usr/bin/switch_app:	file format elf32-mips

Disassembly of section .text:

00629654 <_ZN16FirmwareDownload5checkEv>:
  629654: 15 01 1c 3c  	lui	$gp, 0x115
  629658: e0 ff bd 27  	addiu	$sp, $sp, -0x20 
  62965c: f0 7a 9c 27  	addiu	$gp, $gp, 0x7af0
  629660: 18 00 b0 af  	sw	$16, 0x18($sp)
  629664: 10 00 bc af  	sw	$gp, 0x10($sp)
  629668: 1c 00 bf af  	sw	$ra, 0x1c($sp)
  62966c: 6b a5 18 0c  	jal	0x6295ac <_ZN16FirmwareDownload3mapEv>
  629670: 25 80 80 00  	move	$16, $4
  629674: 25 20 40 00  	move	$4, $2
  629678: 10 00 bc 8f  	lw	$gp, 0x10($sp)
  62967c: 04 00 80 10  	beqz	$4, 0x629690 <_ZN16FirmwareDownload5checkEv+0x3c>
  629680: ff ff 02 24  	addiu	$2, $zero, -0x1 
  629684: 34 85 99 8f  	lw	$25, -0x7acc($gp)
  629688: 25 10 11 04  	bal	0x62d720 <firmware_check>
  62968c: 08 00 05 8e  	lw	$5, 0x8($16)
  629690: 1c 00 bf 8f  	lw	$ra, 0x1c($sp)
  629694: 01 00 42 2c  	sltiu	$2, $2, 0x1
  629698: 18 00 b0 8f  	lw	$16, 0x18($sp)
  62969c: 08 00 e0 03  	jr	$ra
  6296a0: 20 00 bd 27  	addiu	$sp, $sp, 0x20

_work/rootfs/usr/bin/switch_app:	file format elf32-mips

Disassembly of section .text:

0062d720 <firmware_check>:
  62d720: 15 01 1c 3c  	lui	$gp, 0x115
  62d724: e8 fe bd 27  	addiu	$sp, $sp, -0x118 
  62d728: f0 7a 9c 27  	addiu	$gp, $gp, 0x7af0
  62d72c: 14 01 bf af  	sw	$ra, 0x114($sp)
  62d730: 10 01 b6 af  	sw	$22, 0x110($sp)
  62d734: 0c 01 b5 af  	sw	$21, 0x10c($sp)
  62d738: 08 01 b4 af  	sw	$20, 0x108($sp)
  62d73c: 04 01 b3 af  	sw	$19, 0x104($sp)
  62d740: 00 01 b2 af  	sw	$18, 0x100($sp)
  62d744: fc 00 b1 af  	sw	$17, 0xfc($sp)
  62d748: f8 00 b0 af  	sw	$16, 0xf8($sp)
  62d74c: 0e 00 80 14  	bnez	$4, 0x62d788 <firmware_check+0x68>
  62d750: 28 00 bc af  	sw	$gp, 0x28($sp)
  62d754: 30 80 82 8f  	lw	$2, -0x7fd0($gp)
  62d758: 00 00 59 8c  	lw	$25, 0x0($2)
  62d75c: 07 00 20 13  	beqz	$25, 0x62d77c <firmware_check+0x5c>
  62d760: b8 00 06 3c  	lui	$6, 0xb8
  62d764: bc 00 04 3c  	lui	$4, 0xbc
  62d768: 44 15 c6 24  	addiu	$6, $6, 0x1544
  62d76c: 74 01 05 24  	addiu	$5, $zero, 0x174
  62d770: 09 f8 20 03  	jalr	$25
  62d774: c4 a9 84 24  	addiu	$4, $4, -0x563c 
  62d778: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d77c: 34 80 99 8f  	lw	$25, -0x7fcc($gp)
  62d780: 09 f8 20 03  	jalr	$25
  62d784: 00 00 00 00  	nop
  62d788: 10 00 82 8c  	lw	$2, 0x10($4)
  62d78c: 25 88 80 00  	move	$17, $4
  62d790: 2b 10 a2 00  	sltu	$2, $5, $2
  62d794: 19 00 40 10  	beqz	$2, 0x62d7fc <firmware_check+0xdc>
  62d798: 25 90 a0 00  	move	$18, $5
  62d79c: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62d7a0: 25 28 00 00  	move	$5, $zero
  62d7a4: 09 f8 20 03  	jalr	$25
  62d7a8: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d7ac: 05 00 42 28  	slti	$2, $2, 0x5
  62d7b0: 2c 00 40 10  	beqz	$2, 0x62d864 <firmware_check+0x144>
  62d7b4: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d7b8: 1c 00 b2 af  	sw	$18, 0x1c($sp)
  62d7bc: 10 00 22 8e  	lw	$2, 0x10($17)
  62d7c0: 18 00 a2 af  	sw	$2, 0x18($sp)
  62d7c4: bc 00 02 3c  	lui	$2, 0xbc
  62d7c8: 2c ad 42 24  	addiu	$2, $2, -0x52d4 
  62d7cc: 14 00 a2 af  	sw	$2, 0x14($sp)
  62d7d0: 7c 01 02 24  	addiu	$2, $zero, 0x17c
  62d7d4: bc 00 07 3c  	lui	$7, 0xbc
  62d7d8: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62d7dc: 04 00 06 24  	addiu	$6, $zero, 0x4
  62d7e0: 10 00 a2 af  	sw	$2, 0x10($sp)
  62d7e4: 84 b9 e7 24  	addiu	$7, $7, -0x467c 
  62d7e8: 25 28 00 00  	move	$5, $zero
  62d7ec: 09 f8 20 03  	jalr	$25
  62d7f0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d7f4: 1b 00 00 10  	b	0x62d864 <firmware_check+0x144>
  62d7f8: 00 00 00 00  	nop
  62d7fc: 78 aa 99 8f  	lw	$25, -0x5588($gp)
  62d800: 73 0e 11 04  	bal	0x6311d0 <mscc_vimage_hdrcheck>
  62d804: f4 00 a5 27  	addiu	$5, $sp, 0xf4
  62d808: 19 00 40 10  	beqz	$2, 0x62d870 <firmware_check+0x150>
  62d80c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d810: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62d814: 25 28 00 00  	move	$5, $zero
  62d818: 09 f8 20 03  	jalr	$25
  62d81c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d820: 05 00 42 28  	slti	$2, $2, 0x5
  62d824: 0f 00 40 10  	beqz	$2, 0x62d864 <firmware_check+0x144>
  62d828: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d82c: f4 00 a2 8f  	lw	$2, 0xf4($sp)
  62d830: bc 00 07 3c  	lui	$7, 0xbc
  62d834: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62d838: 04 00 06 24  	addiu	$6, $zero, 0x4
  62d83c: 84 b9 e7 24  	addiu	$7, $7, -0x467c 
  62d840: 18 00 a2 af  	sw	$2, 0x18($sp)
  62d844: bc 00 02 3c  	lui	$2, 0xbc
  62d848: 25 28 00 00  	move	$5, $zero
  62d84c: 48 ad 42 24  	addiu	$2, $2, -0x52b8 
  62d850: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d854: 14 00 a2 af  	sw	$2, 0x14($sp)
  62d858: 81 01 02 24  	addiu	$2, $zero, 0x181
  62d85c: 09 f8 20 03  	jalr	$25
  62d860: 10 00 a2 af  	sw	$2, 0x10($sp)
  62d864: e3 ff 10 3c  	lui	$16, 0xffe3
  62d868: 60 00 00 10  	b	0x62d9ec <firmware_check+0x2cc>
  62d86c: 06 00 10 26  	addiu	$16, $16, 0x6
  62d870: 51 b5 18 0c  	jal	0x62d544 <_Z16firmware_fis_actv>
  62d874: 30 00 b3 27  	addiu	$19, $sp, 0x30
  62d878: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d87c: 25 28 40 00  	move	$5, $2
  62d880: 5c 95 99 8f  	lw	$25, -0x6aa4($gp)
  62d884: 09 f8 20 03  	jalr	$25
  62d888: 25 20 60 02  	move	$4, $19
  62d88c: 34 00 40 14  	bnez	$2, 0x62d960 <firmware_check+0x240>
  62d890: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d894: 70 95 99 8f  	lw	$25, -0x6a90($gp)
  62d898: 98 00 a5 27  	addiu	$5, $sp, 0x98
  62d89c: 25 20 60 02  	move	$4, $19
  62d8a0: 54 10 11 04  	bal	0x6319f4 <mscc_firmware_fw_vimage_get>
  62d8a4: 01 00 14 24  	addiu	$20, $zero, 0x1
  62d8a8: 26 00 40 14  	bnez	$2, 0x62d944 <firmware_check+0x224>
  62d8ac: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d8b0: 28 d3 99 8f  	lw	$25, -0x2cd8($gp)
  62d8b4: 14 00 35 26  	addiu	$21, $17, 0x14
  62d8b8: ac 00 b0 27  	addiu	$16, $sp, 0xac
  62d8bc: 20 00 06 24  	addiu	$6, $zero, 0x20
  62d8c0: 25 28 00 02  	move	$5, $16
  62d8c4: 09 f8 20 03  	jalr	$25
  62d8c8: 25 20 a0 02  	move	$4, $21
  62d8cc: 25 28 00 00  	move	$5, $zero
  62d8d0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d8d4: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d8d8: 25 b0 40 00  	move	$22, $2
  62d8dc: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62d8e0: 09 f8 20 03  	jalr	$25
  62d8e4: 01 00 54 2c  	sltiu	$20, $2, 0x1
  62d8e8: 07 00 42 28  	slti	$2, $2, 0x7
  62d8ec: 15 00 40 10  	beqz	$2, 0x62d944 <firmware_check+0x224>
  62d8f0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d8f4: 48 00 c0 16  	bnez	$22, 0x62da18 <firmware_check+0x2f8>
  62d8f8: bc 00 02 3c  	lui	$2, 0xbc
  62d8fc: bc 00 02 3c  	lui	$2, 0xbc
  62d900: 10 ad 42 24  	addiu	$2, $2, -0x52f0 
  62d904: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62d908: bc 00 07 3c  	lui	$7, 0xbc
  62d90c: 18 00 a2 af  	sw	$2, 0x18($sp)
  62d910: bc 00 02 3c  	lui	$2, 0xbc
  62d914: 64 b9 e7 24  	addiu	$7, $7, -0x469c 
  62d918: 20 00 b5 af  	sw	$21, 0x20($sp)
  62d91c: 5c ad 42 24  	addiu	$2, $2, -0x52a4 
  62d920: 1c 00 b0 af  	sw	$16, 0x1c($sp)
  62d924: 06 00 06 24  	addiu	$6, $zero, 0x6
  62d928: 14 00 a2 af  	sw	$2, 0x14($sp)
  62d92c: 68 01 02 24  	addiu	$2, $zero, 0x168
  62d930: 25 28 00 00  	move	$5, $zero
  62d934: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d938: 09 f8 20 03  	jalr	$25
  62d93c: 10 00 a2 af  	sw	$2, 0x10($sp)
  62d940: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d944: 7c 95 99 8f  	lw	$25, -0x6a84($gp)
  62d948: e3 ff 10 3c  	lui	$16, 0xffe3
  62d94c: 25 20 60 02  	move	$4, $19
  62d950: 09 f8 20 03  	jalr	$25
  62d954: 0f 00 10 26  	addiu	$16, $16, 0xf
  62d958: 24 00 80 12  	beqz	$20, 0x62d9ec <firmware_check+0x2cc>
  62d95c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d960: 7c aa 99 8f  	lw	$25, -0x5584($gp)
  62d964: 01 00 06 24  	addiu	$6, $zero, 0x1
  62d968: 25 28 60 02  	move	$5, $19
  62d96c: 12 0f 11 04  	bal	0x6315b8 <mscc_vimage_find_tlv>
  62d970: 25 20 20 02  	move	$4, $17
  62d974: 2a 00 40 10  	beqz	$2, 0x62da20 <firmware_check+0x300>
  62d978: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d97c: 80 aa 99 8f  	lw	$25, -0x5580($gp)
  62d980: 25 28 40 00  	move	$5, $2
  62d984: 38 00 a6 8f  	lw	$6, 0x38($sp)
  62d988: 3e 0e 11 04  	bal	0x631284 <mscc_vimage_validate>
  62d98c: 25 20 20 02  	move	$4, $17
  62d990: 31 00 40 14  	bnez	$2, 0x62da58 <firmware_check+0x338>
  62d994: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d998: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62d99c: 25 28 00 00  	move	$5, $zero
  62d9a0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d9a4: 09 f8 20 03  	jalr	$25
  62d9a8: e3 ff 10 3c  	lui	$16, 0xffe3
  62d9ac: 05 00 42 28  	slti	$2, $2, 0x5
  62d9b0: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62d9b4: 0d 00 40 10  	beqz	$2, 0x62d9ec <firmware_check+0x2cc>
  62d9b8: 17 00 10 26  	addiu	$16, $16, 0x17
  62d9bc: bc 00 02 3c  	lui	$2, 0xbc
  62d9c0: 7c ad 42 24  	addiu	$2, $2, -0x5284 
  62d9c4: 14 00 a2 af  	sw	$2, 0x14($sp)
  62d9c8: 8d 01 02 24  	addiu	$2, $zero, 0x18d
  62d9cc: bc 00 07 3c  	lui	$7, 0xbc
  62d9d0: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62d9d4: 04 00 06 24  	addiu	$6, $zero, 0x4
  62d9d8: 10 00 a2 af  	sw	$2, 0x10($sp)
  62d9dc: 84 b9 e7 24  	addiu	$7, $7, -0x467c 
  62d9e0: 25 28 00 00  	move	$5, $zero
  62d9e4: 09 f8 20 03  	jalr	$25
  62d9e8: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62d9ec: 14 01 bf 8f  	lw	$ra, 0x114($sp)
  62d9f0: 25 10 00 02  	move	$2, $16
  62d9f4: 10 01 b6 8f  	lw	$22, 0x110($sp)
  62d9f8: 0c 01 b5 8f  	lw	$21, 0x10c($sp)
  62d9fc: 08 01 b4 8f  	lw	$20, 0x108($sp)
  62da00: 04 01 b3 8f  	lw	$19, 0x104($sp)
  62da04: 00 01 b2 8f  	lw	$18, 0x100($sp)
  62da08: fc 00 b1 8f  	lw	$17, 0xfc($sp)
  62da0c: f8 00 b0 8f  	lw	$16, 0xf8($sp)
  62da10: 08 00 e0 03  	jr	$ra
  62da14: 18 01 bd 27  	addiu	$sp, $sp, 0x118
  62da18: ba ff 00 10  	b	0x62d904 <firmware_check+0x1e4>
  62da1c: 1c ad 42 24  	addiu	$2, $2, -0x52e4 
  62da20: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62da24: 25 28 00 00  	move	$5, $zero
  62da28: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62da2c: 09 f8 20 03  	jalr	$25
  62da30: e3 ff 10 3c  	lui	$16, 0xffe3
  62da34: 05 00 42 28  	slti	$2, $2, 0x5
  62da38: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62da3c: eb ff 40 10  	beqz	$2, 0x62d9ec <firmware_check+0x2cc>
  62da40: 16 00 10 26  	addiu	$16, $16, 0x16
  62da44: bc 00 02 3c  	lui	$2, 0xbc
  62da48: 90 ad 42 24  	addiu	$2, $2, -0x5270 
  62da4c: 14 00 a2 af  	sw	$2, 0x14($sp)
  62da50: de ff 00 10  	b	0x62d9cc <firmware_check+0x2ac>
  62da54: 91 01 02 24  	addiu	$2, $zero, 0x191
  62da58: 7c aa 99 8f  	lw	$25, -0x5584($gp)
  62da5c: 25 30 00 00  	move	$6, $zero
  62da60: 25 28 60 02  	move	$5, $19
  62da64: d4 0e 11 04  	bal	0x6315b8 <mscc_vimage_find_tlv>
  62da68: 25 20 20 02  	move	$4, $17
  62da6c: 0f 00 40 14  	bnez	$2, 0x62daac <firmware_check+0x38c>
  62da70: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62da74: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62da78: 25 28 00 00  	move	$5, $zero
  62da7c: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62da80: 09 f8 20 03  	jalr	$25
  62da84: e3 ff 10 3c  	lui	$16, 0xffe3
  62da88: 05 00 42 28  	slti	$2, $2, 0x5
  62da8c: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62da90: d6 ff 40 10  	beqz	$2, 0x62d9ec <firmware_check+0x2cc>
  62da94: 18 00 10 26  	addiu	$16, $16, 0x18
  62da98: bc 00 02 3c  	lui	$2, 0xbc
  62da9c: b4 ad 42 24  	addiu	$2, $2, -0x524c 
  62daa0: 14 00 a2 af  	sw	$2, 0x14($sp)
  62daa4: c9 ff 00 10  	b	0x62d9cc <firmware_check+0x2ac>
  62daa8: 97 01 02 24  	addiu	$2, $zero, 0x197
  62daac: 10 00 24 8e  	lw	$4, 0x10($17)
  62dab0: 2b 10 92 00  	sltu	$2, $4, $18
  62dab4: cd ff 40 10  	beqz	$2, 0x62d9ec <firmware_check+0x2cc>
  62dab8: 25 80 00 00  	move	$16, $zero
  62dabc: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62dac0: 23 90 44 02  	subu	$18, $18, $4
  62dac4: 21 80 24 02  	addu	$16, $17, $4
  62dac8: 25 28 00 00  	move	$5, $zero
  62dacc: 09 f8 20 03  	jalr	$25
  62dad0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62dad4: 05 00 42 28  	slti	$2, $2, 0x5
  62dad8: 10 00 40 10  	beqz	$2, 0x62db1c <firmware_check+0x3fc>
  62dadc: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62dae0: bc 00 02 3c  	lui	$2, 0xbc
  62dae4: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62dae8: bc 00 07 3c  	lui	$7, 0xbc
  62daec: 1c 00 b2 af  	sw	$18, 0x1c($sp)
  62daf0: c8 ad 42 24  	addiu	$2, $2, -0x5238 
  62daf4: 18 00 b0 af  	sw	$16, 0x18($sp)
  62daf8: 84 b9 e7 24  	addiu	$7, $7, -0x467c 
  62dafc: 14 00 a2 af  	sw	$2, 0x14($sp)
  62db00: a1 01 02 24  	addiu	$2, $zero, 0x1a1
  62db04: 04 00 06 24  	addiu	$6, $zero, 0x4
  62db08: 25 28 00 00  	move	$5, $zero
  62db0c: 10 00 a2 af  	sw	$2, 0x10($sp)
  62db10: 09 f8 20 03  	jalr	$25
  62db14: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62db18: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62db1c: bc 00 13 3c  	lui	$19, 0xbc
  62db20: bc 00 14 3c  	lui	$20, 0xbc
  62db24: e0 ad 73 26  	addiu	$19, $19, -0x5220 
  62db28: a4 01 15 24  	addiu	$21, $zero, 0x1a4
  62db2c: 84 b9 94 26  	addiu	$20, $20, -0x467c 
  62db30: 15 00 42 2e  	sltiu	$2, $18, 0x15
  62db34: 2a 00 40 14  	bnez	$2, 0x62dbe0 <firmware_check+0x4c0>
  62db38: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62db3c: 25 28 00 00  	move	$5, $zero
  62db40: 09 f8 20 03  	jalr	$25
  62db44: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62db48: 05 00 42 28  	slti	$2, $2, 0x5
  62db4c: 0b 00 40 10  	beqz	$2, 0x62db7c <firmware_check+0x45c>
  62db50: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62db54: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  62db58: 04 00 06 24  	addiu	$6, $zero, 0x4
  62db5c: 25 28 00 00  	move	$5, $zero
  62db60: 18 00 b0 af  	sw	$16, 0x18($sp)
  62db64: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62db68: 14 00 b3 af  	sw	$19, 0x14($sp)
  62db6c: 10 00 b5 af  	sw	$21, 0x10($sp)
  62db70: 09 f8 20 03  	jalr	$25
  62db74: 25 38 80 02  	move	$7, $20
  62db78: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62db7c: 80 95 99 8f  	lw	$25, -0x6a80($gp)
  62db80: 25 28 40 02  	move	$5, $18
  62db84: 36 13 11 04  	bal	0x632860 <mscc_vimage_stage2_check_tlv>
  62db88: 25 20 00 02  	move	$4, $16
  62db8c: 10 00 40 14  	bnez	$2, 0x62dbd0 <firmware_check+0x4b0>
  62db90: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62db94: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  62db98: 25 28 00 00  	move	$5, $zero
  62db9c: 09 f8 20 03  	jalr	$25
  62dba0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  62dba4: 05 00 42 28  	slti	$2, $2, 0x5
  62dba8: 2e ff 40 10  	beqz	$2, 0x62d864 <firmware_check+0x144>
  62dbac: 28 00 bc 8f  	lw	$gp, 0x28($sp)
  62dbb0: bc 00 02 3c  	lui	$2, 0xbc
  62dbb4: 18 00 b0 af  	sw	$16, 0x18($sp)
  62dbb8: 23 88 11 02  	subu	$17, $16, $17
  62dbbc: f4 ad 42 24  	addiu	$2, $2, -0x520c 
  62dbc0: 1c 00 b1 af  	sw	$17, 0x1c($sp)
  62dbc4: 14 00 a2 af  	sw	$2, 0x14($sp)
  62dbc8: 02 ff 00 10  	b	0x62d7d4 <firmware_check+0xb4>
  62dbcc: a6 01 02 24  	addiu	$2, $zero, 0x1a6
  62dbd0: 08 00 02 8e  	lw	$2, 0x8($16)
  62dbd4: 21 80 02 02  	addu	$16, $16, $2
  62dbd8: d5 ff 00 10  	b	0x62db30 <firmware_check+0x410>
  62dbdc: 23 90 42 02  	subu	$18, $18, $2
  62dbe0: 82 ff 00 10  	b	0x62d9ec <firmware_check+0x2cc>
  62dbe4: 25 80 00 00  	move	$16, $zero
