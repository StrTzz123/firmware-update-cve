
_work/rootfs/usr/bin/switch_app:	file format elf32-mips

Disassembly of section .text:

00631284 <mscc_vimage_validate>:
  631284: a0 ff bd 27  	addiu	$sp, $sp, -0x60 
  631288: 15 01 1c 3c  	lui	$gp, 0x115
  63128c: 02 00 02 24  	addiu	$2, $zero, 0x2
  631290: 4c 00 b2 af  	sw	$18, 0x4c($sp)
  631294: f0 7a 9c 27  	addiu	$gp, $gp, 0x7af0
  631298: 58 00 be af  	sw	$fp, 0x58($sp)
  63129c: 25 f0 a0 03  	move	$fp, $sp
  6312a0: 50 00 b3 af  	sw	$19, 0x50($sp)
  6312a4: 25 98 a0 00  	move	$19, $5
  6312a8: 48 00 b1 af  	sw	$17, 0x48($sp)
  6312ac: 25 88 80 00  	move	$17, $4
  6312b0: 44 00 b0 af  	sw	$16, 0x44($sp)
  6312b4: 5c 00 bf af  	sw	$ra, 0x5c($sp)
  6312b8: 54 00 b4 af  	sw	$20, 0x54($sp)
  6312bc: 20 00 bc af  	sw	$gp, 0x20($sp)
  6312c0: 58 00 92 8c  	lw	$18, 0x58($4)
  6312c4: 51 00 42 12  	beq	$18, $2, 0x63140c <mscc_vimage_validate+0x188>
  6312c8: 25 80 c0 00  	move	$16, $6
  6312cc: 03 00 02 24  	addiu	$2, $zero, 0x3
  6312d0: 4e 00 42 12  	beq	$18, $2, 0x63140c <mscc_vimage_validate+0x188>
  6312d4: 01 00 02 24  	addiu	$2, $zero, 0x1
  6312d8: 51 00 42 16  	bne	$18, $2, 0x631420 <mscc_vimage_validate+0x19c>
  6312dc: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  6312e0: 10 00 02 24  	addiu	$2, $zero, 0x10
  6312e4: 4f 00 c2 14  	bne	$6, $2, 0x631424 <mscc_vimage_validate+0x1a0>
  6312e8: 25 28 00 00  	move	$5, $zero
  6312ec: 0e 00 02 26  	addiu	$2, $16, 0xe
  6312f0: 54 da 99 8f  	lw	$25, -0x25ac($gp)
  6312f4: 25 28 00 00  	move	$5, $zero
  6312f8: c2 10 02 00  	srl	$2, $2, 0x3
  6312fc: 25 30 00 02  	move	$6, $16
  631300: c0 10 02 00  	sll	$2, $2, 0x3
  631304: 23 e8 a2 03  	subu	$sp, $sp, $2
  631308: 20 00 b4 27  	addiu	$20, $sp, 0x20
  63130c: 09 f8 20 03  	jalr	$25
  631310: 25 20 80 02  	move	$4, $20
  631314: 2b 10 33 02  	sltu	$2, $17, $19
  631318: 61 00 40 10  	beqz	$2, 0x6314a0 <mscc_vimage_validate+0x21c>
  63131c: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  631320: 10 00 22 8e  	lw	$2, 0x10($17)
  631324: 21 18 22 02  	addu	$3, $17, $2
  631328: 2b 18 63 02  	sltu	$3, $19, $3
  63132c: 5d 00 60 10  	beqz	$3, 0x6314a4 <mscc_vimage_validate+0x220>
  631330: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  631334: 23 18 71 02  	subu	$3, $19, $17
  631338: 28 00 d1 af  	sw	$17, 0x28($fp)
  63133c: 21 20 70 02  	addu	$4, $19, $16
  631340: 30 00 d4 af  	sw	$20, 0x30($fp)
  631344: 23 10 43 00  	subu	$2, $2, $3
  631348: 2c 00 c3 af  	sw	$3, 0x2c($fp)
  63134c: 34 00 d0 af  	sw	$16, 0x34($fp)
  631350: 23 10 50 00  	subu	$2, $2, $16
  631354: 38 00 c4 af  	sw	$4, 0x38($fp)
  631358: 3c 00 c2 af  	sw	$2, 0x3c($fp)
  63135c: 02 00 02 24  	addiu	$2, $zero, 0x2
  631360: 5b 00 42 12  	beq	$18, $2, 0x6314d0 <mscc_vimage_validate+0x24c>
  631364: 03 00 02 24  	addiu	$2, $zero, 0x3
  631368: 64 00 42 12  	beq	$18, $2, 0x6314fc <mscc_vimage_validate+0x278>
  63136c: 01 00 02 24  	addiu	$2, $zero, 0x1
  631370: 67 00 42 16  	bne	$18, $2, 0x631510 <mscc_vimage_validate+0x28c>
  631374: 25 28 00 00  	move	$5, $zero
  631378: 03 00 05 24  	addiu	$5, $zero, 0x3
  63137c: 28 00 c4 27  	addiu	$4, $fp, 0x28
  631380: 14 c3 18 0c  	jal	0x630c50 <vtss_appl_firmware_control_image_upload_set+0x3e4>
  631384: 25 30 80 02  	move	$6, $20
  631388: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  63138c: 08 00 40 10  	beqz	$2, 0x6313b0 <mscc_vimage_validate+0x12c>
  631390: 25 90 40 00  	move	$18, $2
  631394: 80 da 99 8f  	lw	$25, -0x2580($gp)
  631398: 25 30 00 02  	move	$6, $16
  63139c: 25 28 60 02  	move	$5, $19
  6313a0: 09 f8 20 03  	jalr	$25
  6313a4: 25 20 80 02  	move	$4, $20
  6313a8: 6e 00 40 10  	beqz	$2, 0x631564 <mscc_vimage_validate+0x2e0>
  6313ac: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  6313b0: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  6313b4: 25 28 00 00  	move	$5, $zero
  6313b8: 09 f8 20 03  	jalr	$25
  6313bc: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6313c0: 07 00 42 28  	slti	$2, $2, 0x7
  6313c4: 1c 00 40 10  	beqz	$2, 0x631438 <mscc_vimage_validate+0x1b4>
  6313c8: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  6313cc: 58 00 22 8e  	lw	$2, 0x58($17)
  6313d0: bc 00 07 3c  	lui	$7, 0xbc
  6313d4: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  6313d8: 06 00 06 24  	addiu	$6, $zero, 0x6
  6313dc: 28 c1 e7 24  	addiu	$7, $7, -0x3ed8 
  6313e0: 18 00 a2 af  	sw	$2, 0x18($sp)
  6313e4: bc 00 02 3c  	lui	$2, 0xbc
  6313e8: 25 28 00 00  	move	$5, $zero
  6313ec: c8 bb 42 24  	addiu	$2, $2, -0x4438 
  6313f0: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6313f4: 14 00 a2 af  	sw	$2, 0x14($sp)
  6313f8: 09 01 02 24  	addiu	$2, $zero, 0x109
  6313fc: 09 f8 20 03  	jalr	$25
  631400: 10 00 a2 af  	sw	$2, 0x10($sp)
  631404: 24 00 00 10  	b	0x631498 <mscc_vimage_validate+0x214>
  631408: 00 00 00 00  	nop
  63140c: 00 ff 02 26  	addiu	$2, $16, -0x100 
  631410: 01 03 42 2c  	sltiu	$2, $2, 0x301
  631414: b6 ff 40 14  	bnez	$2, 0x6312f0 <mscc_vimage_validate+0x6c>
  631418: 0e 00 02 26  	addiu	$2, $16, 0xe
  63141c: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  631420: 25 28 00 00  	move	$5, $zero
  631424: 09 f8 20 03  	jalr	$25
  631428: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  63142c: 05 00 42 28  	slti	$2, $2, 0x5
  631430: 0d 00 40 14  	bnez	$2, 0x631468 <mscc_vimage_validate+0x1e4>
  631434: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  631438: 25 90 00 00  	move	$18, $zero
  63143c: 25 e8 c0 03  	move	$sp, $fp
  631440: 25 10 40 02  	move	$2, $18
  631444: 5c 00 bf 8f  	lw	$ra, 0x5c($sp)
  631448: 58 00 be 8f  	lw	$fp, 0x58($sp)
  63144c: 54 00 b4 8f  	lw	$20, 0x54($sp)
  631450: 50 00 b3 8f  	lw	$19, 0x50($sp)
  631454: 4c 00 b2 8f  	lw	$18, 0x4c($sp)
  631458: 48 00 b1 8f  	lw	$17, 0x48($sp)
  63145c: 44 00 b0 8f  	lw	$16, 0x44($sp)
  631460: 08 00 e0 03  	jr	$ra
  631464: 60 00 bd 27  	addiu	$sp, $sp, 0x60
  631468: bc 00 02 3c  	lui	$2, 0xbc
  63146c: 40 bb 42 24  	addiu	$2, $2, -0x44c0 
  631470: 14 00 a2 af  	sw	$2, 0x14($sp)
  631474: d3 00 02 24  	addiu	$2, $zero, 0xd3
  631478: bc 00 07 3c  	lui	$7, 0xbc
  63147c: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  631480: 04 00 06 24  	addiu	$6, $zero, 0x4
  631484: 10 00 a2 af  	sw	$2, 0x10($sp)
  631488: 28 c1 e7 24  	addiu	$7, $7, -0x3ed8 
  63148c: 25 28 00 00  	move	$5, $zero
  631490: 09 f8 20 03  	jalr	$25
  631494: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  631498: e8 ff 00 10  	b	0x63143c <mscc_vimage_validate+0x1b8>
  63149c: 25 90 00 00  	move	$18, $zero
  6314a0: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  6314a4: 25 28 00 00  	move	$5, $zero
  6314a8: 09 f8 20 03  	jalr	$25
  6314ac: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6314b0: 05 00 42 28  	slti	$2, $2, 0x5
  6314b4: e0 ff 40 10  	beqz	$2, 0x631438 <mscc_vimage_validate+0x1b4>
  6314b8: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  6314bc: bc 00 02 3c  	lui	$2, 0xbc
  6314c0: 5c bb 42 24  	addiu	$2, $2, -0x44a4 
  6314c4: 14 00 a2 af  	sw	$2, 0x14($sp)
  6314c8: eb ff 00 10  	b	0x631478 <mscc_vimage_validate+0x1f4>
  6314cc: ea 00 02 24  	addiu	$2, $zero, 0xea
  6314d0: bc 00 06 3c  	lui	$6, 0xbc
  6314d4: 10 00 b0 af  	sw	$16, 0x10($sp)
  6314d8: 25 38 60 02  	move	$7, $19
  6314dc: 94 bb c6 24  	addiu	$6, $6, -0x446c 
  6314e0: 03 00 05 24  	addiu	$5, $zero, 0x3
  6314e4: d4 c3 18 0c  	jal	0x630f50 <vtss_appl_firmware_control_image_upload_set+0x6e4>
  6314e8: 28 00 c4 27  	addiu	$4, $fp, 0x28
  6314ec: b0 ff 40 10  	beqz	$2, 0x6313b0 <mscc_vimage_validate+0x12c>
  6314f0: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  6314f4: d1 ff 00 10  	b	0x63143c <mscc_vimage_validate+0x1b8>
  6314f8: 01 00 12 24  	addiu	$18, $zero, 0x1
  6314fc: bc 00 06 3c  	lui	$6, 0xbc
  631500: 10 00 b0 af  	sw	$16, 0x10($sp)
  631504: 25 38 60 02  	move	$7, $19
  631508: f5 ff 00 10  	b	0x6314e0 <mscc_vimage_validate+0x25c>
  63150c: 9c bb c6 24  	addiu	$6, $6, -0x4464 
  631510: 09 f8 20 03  	jalr	$25
  631514: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  631518: 09 00 42 28  	slti	$2, $2, 0x9
  63151c: a4 ff 40 10  	beqz	$2, 0x6313b0 <mscc_vimage_validate+0x12c>
  631520: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  631524: 58 00 22 8e  	lw	$2, 0x58($17)
  631528: bc 00 07 3c  	lui	$7, 0xbc
  63152c: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  631530: 08 00 06 24  	addiu	$6, $zero, 0x8
  631534: 28 c1 e7 24  	addiu	$7, $7, -0x3ed8 
  631538: 18 00 a2 af  	sw	$2, 0x18($sp)
  63153c: bc 00 02 3c  	lui	$2, 0xbc
  631540: 25 28 00 00  	move	$5, $zero
  631544: a4 bb 42 24  	addiu	$2, $2, -0x445c 
  631548: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  63154c: 14 00 a2 af  	sw	$2, 0x14($sp)
  631550: 07 01 02 24  	addiu	$2, $zero, 0x107
  631554: 09 f8 20 03  	jalr	$25
  631558: 10 00 a2 af  	sw	$2, 0x10($sp)
  63155c: 94 ff 00 10  	b	0x6313b0 <mscc_vimage_validate+0x12c>
  631560: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  631564: 70 80 99 8f  	lw	$25, -0x7f90($gp)
  631568: 25 28 00 00  	move	$5, $zero
  63156c: 09 f8 20 03  	jalr	$25
  631570: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  631574: 07 00 42 28  	slti	$2, $2, 0x7
  631578: de ff 40 10  	beqz	$2, 0x6314f4 <mscc_vimage_validate+0x270>
  63157c: 20 00 dc 8f  	lw	$gp, 0x20($fp)
  631580: bc 00 02 3c  	lui	$2, 0xbc
  631584: 74 80 99 8f  	lw	$25, -0x7f8c($gp)
  631588: bc 00 07 3c  	lui	$7, 0xbc
  63158c: 7c bb 42 24  	addiu	$2, $2, -0x4484 
  631590: 28 c1 e7 24  	addiu	$7, $7, -0x3ed8 
  631594: 14 00 a2 af  	sw	$2, 0x14($sp)
  631598: f3 00 02 24  	addiu	$2, $zero, 0xf3
  63159c: 06 00 06 24  	addiu	$6, $zero, 0x6
  6315a0: 25 28 00 00  	move	$5, $zero
  6315a4: 10 00 a2 af  	sw	$2, 0x10($sp)
  6315a8: 09 f8 20 03  	jalr	$25
  6315ac: 1c 00 04 24  	addiu	$4, $zero, 0x1c
  6315b0: a2 ff 00 10  	b	0x63143c <mscc_vimage_validate+0x1b8>
  6315b4: 00 00 00 00  	nop
