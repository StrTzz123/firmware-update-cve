#!/usr/bin/env python3
"""B06-26 Digitus DN-651154 V3.0.6.1 - build the report screenshots with tools/shot/shot.py.

usage: python3 -I make_shots.py <extracted_rootfs> <poc/logs dir> <report_dir>

  image/1.png  runos_upgrade crc_check()      - disassembly (the only integrity check)
  image/2.png  runos_upgrade main()           - disassembly (gates -> flash, no signature step)
  image/3.png  update entry points            - httpd disassembly, web form, sbin/upgrade.sh
  image/4_emulation.png  full-system QEMU serial console (logs/fullsystem_transcript.txt)
  image/5_emulation.png  qemu-user matrix + syscall trace (logs/emu_user_log.txt, *_strace.txt)

Every line shown is taken from the firmware / from the captured logs; lines added by this
script start with "# " (transcripts) or " ; " (comments after an instruction).
Also writes poc/runos_upgrade_disasm.txt (raw llvm-objdump listings of the functions used).
"""
import json, re, subprocess, sys
from pathlib import Path

rootfs, logs, rep = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]).resolve()
shot = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
image = rep / 'image'; image.mkdir(exist_ok=True)
RANGES = [('40043c', '400720', 'main: lock, header&length check, crc check, size vs "Image" partition, flash open, erase loop'),
          ('400c8c', '400d04', 'main: exit path (fclose of the image FILE* that is NULL when a check failed)'),
          ('401040', '4010a0', 'nvram_get_int(): atoi(nvram_get(name)), 0 when NVRAM is unavailable/unset'),
          ('400d30', '400d80', 'nvram_get(): open("/dev/nvram", O_RDWR)'),
          ('401f20', '4022c8', 'header_check(): magic, product_model_check gate (fail-open), ProductID strcmp, expected length'),
          ('402130', '4022c8', 'check_image(): read 0x100 bytes of /tmp/linux.trx, header_check, stat size'),
          ('4022c8', '402594', 'crc_check(): size floor, "Image" partition size, header CRC32, body CRC32'),
          ('4027d0', '4027ec', 'crc32(): table at 0x4198c0'),
          ('405150', '40529c', 'mtd_part_size("Image"): /proc/mtd lookup'),
          ('404238', '4042e4', 'flash_mtd_open(): snprintf("/dev/mtd%d") + open')]

def objdump(binary, start, end):
    out = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', '--start-address=0x' + start,
                          '--stop-address=0x' + end, str(binary)], capture_output=True, text=True).stdout
    lines = []
    for l in out.split('\n')[6:]:
        m = re.match(r'\s+([0-9a-f]+):\s+(\S+)\s*(.*)', l)
        if m:
            lines.append((m.group(1), m.group(2), re.sub(r'\s*<[^>]*>\s*$', '', m.group(3)).strip()))
    return lines

def excerpt(binary, start, end, notes=None, keep=None):
    """instructions of [start,end) as text lines; `notes` maps an address to a comment,
    `keep` is a list of (first,last) address ranges to keep (others are replaced by ' ... ')."""
    notes = notes or {}
    out, gap = [], False
    for addr, mn, ops in objdump(binary, start, end):
        if mn == 'nop':
            continue
        if keep and not any(a <= addr <= b for a, b in keep):
            gap = True; continue
        if gap and out:
            out.append('      ...')
        gap = False
        text = '%s:  %-7s %s' % (addr, mn, ops)
        if addr in notes:
            text += ' ' * max(2, 58 - len(text)) + '; ' + notes[addr]
        out.append(text)
    return out

def hl(lines, needles):
    """line numbers (1-based) of the lines that contain any of the needles"""
    return [i + 1 for i, l in enumerate(lines) if any(n in l for n in needles)]

specs = []
U = rootfs / 'runos/bin/runos_upgrade'
H = rootfs / 'runos/bin/httpd'

# ---------------------------------------------------------------- 1: crc_check()
S = '4022c8'
n1 = {'4022fc': 'open(argv[1] = "/tmp/linux.trx", O_RDONLY)', '402338': 'fstat(fd, &st)',
      '40235c': 'st.st_size', '402364': '0x200040 = 2 MiB + 64-byte header',
      '402370': 'smaller -> "Firmware image size is invalid!" (ret -2)',
      '402380': '"Image"', '402388': 'mtd_part_size("Image"): reads /proc/mtd',
      '402398': 'partition >= file size -> continue, else "size is invalid!"',
      '4023d4': 'st_size', '4023dc': 'PROT_READ', '4023e0': 'mmap(NULL, size, PROT_READ, MAP_SHARED, fd, 0)',
      '40242c': '64', '402430': 'copy the 64-byte uImage header to a local buffer',
      '402448': '4', '40244c': 'memset(&hdr.ih_hcrc, 0, 4)', '402454': 'crc = 0',
      '402460': 'crc32(0, hdr, 64)          <- plain CRC32 (table 0x4198c0)',
      '402470': 'hdr.ih_hcrc from the file', '402478': 'ntohl() = identity on big-endian MIPS',
      '402484': 'equal -> header CRC OK', '40248c': 'ret = -3',
      '402498': 'printf("Firmware image header has invalid CRC!")',
      '4024b0': 'hdr.ih_dcrc from the file', '4024c8': 'st_size - 64', '4024d4': 'payload must fit in the file',
      '4024e8': 'printf("...image is corrupted!...")', '402500': 'payload = file + 64',
      '402504': 'crc = 0', '402510': 'crc32(0, payload, ih_dcrc)   <- plain CRC32',
      '402520': 'hdr.ih_dcrc', '402534': 'equal -> return 0: IMAGE ACCEPTED',
      '40253c': 'ret = -3', '402548': 'printf("Firmware image body has invalid CRC!")'}
l1 = excerpt(U, S, '402558', n1, keep=[('4022f4', '40239c'), ('4023c0', '4023f8'), ('402424', '40254c')])
specs.append(dict(output=str(image / '1.png'), lang='text', start_line=1, code='\n'.join(l1),
                  title='runos_upgrade (stripped, static) crc_check() @0x4022c8: the only "integrity" check is two CRC32 compares',
                  hl_lines=hl(l1, ['crc32(', 'IMAGE ACCEPTED', 'mtd_part_size("Image")'])))

# ---------------------------------------------------------------- 2: main()
n2 = {'4004f4': 'lock /var/spool/upgrade.lock', '400500': '"/tmp/linux.trx"',
      '400504': 'GATE 1: header magic + model name + length  (0x402130)',
      '400514': '0 -> next gate', '400520': '"header & length check failed.\\n"', '400530': 'fwrite() to /dev/console',
      '400540': '-> exit, nothing flashed', '40054c': 'GATE 2: CRC32 of header and body  (0x4022c8)',
      '40055c': '0 -> image accepted, no further verification', '400564': '"crc check failed.\\n"',
      '400578': 'fwrite() to /dev/console', '400584': '-> exit, nothing flashed',
      '400598': '"r"', '40059c': 'fopen(argv[1], "r")', '4005c4': '"Image"',
      '4005cc': 'mtd_part_size("Image")', '4005e8': 'stat(argv[1], &st)', '40060c': 'st.st_size',
      '40062c': '"Image" partition size', '400630': 'partition < file ?', '400634': 'not larger -> continue',
      '400640': '"file %s too large.\\n"', '40065c': '-> exit', '400668': 'file size',
      '400670': '"upgrade_status"', '400674': 'nvram_get_int()', '400688': '"file name=%s image_size=0x%x upgrade_status=%d\\n"',
      '400698': 'fprintf(console, ...)  <- printed by every accepted image',
      '4006a0': '"Image"', '4006a8': 'O_RDWR', '4006ac': 'flash_mtd_open("Image", O_RDWR)  -> erase + write + reboot',
      '400764': 'erase length 0x40000', '400778': 'MEMERASE', '400780': 'ioctl(fd, MEMERASE, {offset, len})'}
l2 = excerpt(U, '4004f4', '400788', n2, keep=[('4004f4', '4006b8'), ('400764', '400784')])
specs.append(dict(output=str(image / '2.png'), lang='text', start_line=1, code='\n'.join(l2),
                  title='runos_upgrade main() @0x4004f4-0x400780: two CRC/length gates, then straight to the flash - no signature step',
                  hl_lines=hl(l2, ['GATE 1', 'GATE 2', 'image accepted', 'flash_mtd_open', 'MEMERASE', 'ioctl(fd'])))

# ---------------------------------------------------------------- 3: entry points
page = (rootfs / 'www/firmware_upgrade.html').read_text(errors='replace').split('\n')
sh = (rootfs / 'sbin/upgrade.sh').read_text(errors='replace').split('\n')
l3 = ['; httpd (runos/bin/httpd, stripped) @0x4139d4-0x4139ec, inside the upload handler that starts',
      '; at 0x4138ac: it launches the flasher once the upload is stored as /tmp/linux.trx']
l3 += excerpt(H, '4139d4', '4139f4', {'4139d8': '0x416cac = "cp -fpR /runos/bin/runos_upgrade /tmp"',
                                     '4139dc': 'PLT system()',
                                     '4139e8': '0x416cd4 = "/tmp/runos_upgrade /tmp/linux.trx&"',
                                     '4139ec': 'PLT system()'})
l3 += ['; ---- www/firmware_upgrade.html:36 (line wrapped for display)',
      '    <form method="post" action="/upgrade.cgi" name="form" target="hidden_frame"',
      '          enctype="multipart/form-data" autocomplete="off">',
      '; ---- sbin/upgrade.sh (line: text)']
for no in (5, 7, 29, 39, 40):
    l3.append('%3d: %s' % (no, sh[no - 1].rstrip()))
assert page[35].strip().startswith('<form method="post" action="/upgrade.cgi"')
assert sh[28].strip().startswith('tftp -g -r') and 'runos_upgrade' in sh[39] and sh[4].strip().startswith('SERVER_IP=')
specs.append(dict(output=str(image / '3.png'), lang='text', start_line=1, code='\n'.join(l3),
                  title='Update entry points: web upload (httpd -> system()), and sbin/upgrade.sh fetching the image over plain TFTP',
                  hl_lines=hl(l3, ['4139dc:  jal', '4139ec:  jal', 'tftp -g -r', '/runos/bin/runos_upgrade  /tmp/'])))

# ---------------------------------------------------------------- 4: full-system serial console
t = (logs / 'fullsystem_transcript.txt').read_text(errors='replace').split('\n')
l4 = ['# qemu-system-mips -name B06-26-poc -M malta -cpu 24Kf -m 256 -accel tcg \\',
      '#   -kernel <datasets/kernels/mipseb>/vmlinux-4.19.0-21-4kc-malta -initrd vm.cpio.gz \\',
      "#   -append 'console=ttyS0,115200 rdinit=/lab/init panic=-1 quiet loglevel=3' -serial file:... -nic none -no-reboot",
      '# (vendor initramfs + /lab/init + /lab/img/*; log: poc/logs/fullsystem_transcript.txt)']
want = ['qemu exit status', 'B06-26 | PoC run', 'Linux (none) 4.19', 'runos_upgrade sha256', 'stand-in /proc/mtd', 'stand-in /dev/mtd6']
i = next(k for k, l in enumerate(t) if l.startswith('--- serial console'))
body = t[i:]
block, img = [], None
for l in body:
    if l.startswith('image: '):
        img = l.split()[1]; block.append(l)
    elif l.startswith('sha256: '):
        block.append(l)
    elif l.startswith('/dev/nvram') and block and not any('NVRAM device is absent' in b for b in block[-2:]):
        block.append('#   (/dev/nvram: No such file or directory)  <- no NVRAM: model gate skipped, status not stored')
    elif l.startswith('=====') or l.startswith('===='):
        continue
    elif img == '1-vendor.trx' and (l.startswith('file name=') or 'Erase flash fail' in l or l.startswith('runos_upgrade exit')):
        block.append(l + ('   <- vendor image: reference' if l.startswith('file name=') else ''))
    elif img == '2-attacker-image.trx' and (l.startswith('file name=') or 'Erase flash fail' in l or l.startswith('runos_upgrade exit')):
        block.append(l + ('          <- ATTACKER IMAGE ACCEPTED (all checks passed)' if l.startswith('file name=') else ''))
    elif img == '3-attacker-image-othermodel.trx' and l.startswith('file name='):
        block.append(l + '   <- foreign model name accepted too')
    elif img == '4-vendor-corrupted.trx' and (l.startswith('crc check failed') or l.startswith('Segmentation') or l.startswith('runos_upgrade exit')):
        block.append(l + ('   <- REJECTED (bad CRC): the CRC check itself works' if l.startswith('crc') else ''))
    elif l.startswith('B06-26 | all images done') or l.startswith('qemu exit status'):
        block.append(l)
l4 += ['# ---- serial console (verbatim; lines starting with "# " are annotations)', '...'] + [x for x in block if not x.startswith('qemu exit')] + ['...']
l4 = [x for x in l4 if not any(k in x for k in ('upgrade_percent', 'ioctl erase', 'Segmentation')) or True]
specs.append(dict(output=str(image / '4_emulation.png'), lang='text', start_line=1, code='\n'.join(l4),
                  title='Level 1, full-system QEMU: unmodified vendor runos_upgrade run inside the vendor initramfs (serial console)',
                  hl_lines=hl(l4, ['ATTACKER IMAGE ACCEPTED', 'foreign model name accepted', 'REJECTED (bad CRC)'])))

# ---------------------------------------------------------------- 5: qemu-user matrix + strace
L = (logs / 'emu_user_log.txt').read_text(errors='replace').split('\n')
l5 = L[0:2] + ['# stand-in /proc/mtd: ' + L[4].split(': ', 1)[1]]
tag = {2: '   <- ATTACKER IMAGE ACCEPTED (all checks passed)',
       3: '   <- ATTACKER IMAGE (foreign model name) ACCEPTED: model gate skipped',
       4: '   <- REJECTED: the CRC32 check itself works',
       5: '   <- REJECTED: the size floor works'}
starts = [i for i, l in enumerate(L) if re.match(r'# [2-5]\. ', l)]
for k, start in enumerate(starts):
    num = int(L[start][2])
    end = starts[k + 1] if k + 1 < len(starts) else len(L)
    blk = [x for x in L[start:end] if x.strip()]
    l5.append(blk[0])                                             # "# N. title"
    l5.append(next(x for x in blk if x.startswith('# image')))    # "# image   : ..."
    l5.append(next(x for x in blk if x.startswith('# command')))  # "# command : ..."
    n_nv = sum(1 for x in blk if x.startswith('/dev/nvram'))
    l5.append('#   (/dev/nvram: No such file or directory) x%d   <- no NVRAM: model gate skipped' % n_nv)
    l5.append(next(x for x in blk if x.startswith('# exit status')).split('   (')[0])
    for x in blk:
        if x.startswith('file name='):
            l5.append(x + tag[num])
        elif x.startswith('upgrade_percent=') or x.startswith('[main]'):
            l5.append(x + tag[num])
        elif x == 'crc check failed.':
            l5.append(x + tag[num])
        elif x.startswith('qemu: uncaught'):
            l5.append(x + '   <- vendor error path crashes (fclose(NULL), see README)')
T = (logs / 'emu_user_strace.txt').read_text(errors='replace').split('\n')
l5 += ['# ---- poc/logs/emu_user_strace.txt (qemu-mips -strace, PoC image), selected lines, verbatim:']
for l in T:
    if re.search(r'read\(5,0x2b22b388,256\)|^2 mmap\(NULL,2097216|open\("/dev/mtd6"|0x80084d02|exit_group', l):
        if '0x80084d02' in l and any('0x80084d02' in x for x in l5):
            continue
        l5.append(l)
specs.append(dict(output=str(image / '5_emulation.png'), lang='text', start_line=1, code='\n'.join(l5),
                  title='Level 2, qemu-user: vendor runos_upgrade under qemu-mips in a sandbox - attacker image passes, controls fail',
                  hl_lines=hl(l5, ['ATTACKER IMAGE ACCEPTED', 'foreign model name) ACCEPTED', 'crc check failed.', '0x80084d02'])))

# ---------------------------------------------------------------- render + raw evidence
for s in specs:
    for l in s['code'].split('\n'):
        assert len(l) <= 150, (s['output'], len(l), l)
    tmp = rep / '_shot_spec.json'; tmp.write_text(json.dumps(s))
    r = subprocess.run([sys.executable, '-I', str(shot), str(tmp)], capture_output=True, text=True)
    print(Path(s['output']).name, 'rc=%d' % r.returncode, (r.stdout + r.stderr).strip().split('\n')[-1][:120])
    tmp.unlink(); Path(s['output'] + '.html').unlink(missing_ok=True)

ev = ['# llvm-objdump -d --no-show-raw-insn runos_upgrade   (sha256 of the file is printed by run_emu.sh / the guest)',
      '# virtual address = file offset + 0x400000 (static binary); runos_upgrade is stripped, names are ours']
for a, b, what in RANGES:
    ev += ['', ';; ---- 0x%s-0x%s : %s' % (a, b, what)]
    ev += ['%s:  %-7s %s' % x for x in objdump(U, a, b)]
ev += ['', ';; ---- httpd main @0x4139d4: system("cp -fpR /runos/bin/runos_upgrade /tmp"); system("/tmp/runos_upgrade /tmp/linux.trx&")']
ev += ['%s:  %-7s %s' % x for x in objdump(H, '4139d4', '4139f4')]
(rep / 'poc/runos_upgrade_disasm.txt').write_text('\n'.join(ev) + '\n')
print('wrote poc/runos_upgrade_disasm.txt (%d lines)' % len(ev))
