#!/usr/bin/env python3
"""Render the B09-01 report screenshots with tools/shot/shot.py from the real artifacts.

Usage: python3 -I make_shots.py <report_dir> <work_root> <emu_run_dir> <firmware.img>
  <work_root>/unpack/rootfs/bin/{brmd5,server}   vendor binaries (debugfs rdump, read-only use)
  <work_root>/unpack/rootfs/etc/crontab          vendor crontab
  <emu_run_dir>/guest.log                        raw virtio-console log of poc/emu/run_qemu.py
Every screenshot is plain text taken from these files or from the commands shown in it. The only
editing is cosmetic: runs of blanks in disassembly lines are collapsed, over-long annotations are
put on a continuation line, and the ANSI colour codes of the guest `ls` output are stripped
(the result is kept as guest.clean.log next to guest.log).
"""
import json, re, subprocess, sys
from pathlib import Path

RD, WORK, RUN, FW = (Path(a).resolve() for a in sys.argv[1:5])
R = WORK / 'unpack/rootfs'
SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
PY = Path.home() / '.conda/envs/iotverify/bin/python'
out = []


def render(name, title, lines, hl):
    lines = [re.sub(r' {3,}', '  ', l) if re.match(r'^[0-9a-f]{8}  ', l) else l for l in lines]
    lines = [l if l.strip() else ' ' for l in lines]
    spec = {'output': str(RD / 'image' / name), 'lang': 'text', 'start_line': 1, 'hl_lines': sorted(set(hl)), 'title': title, 'code': '\n'.join(lines)}
    tmp = WORK / (name + '.spec.json')
    tmp.write_text(json.dumps(spec))
    r = subprocess.run([str(PY), str(SHOT), str(tmp)], capture_output=True, text=True)
    print(r.stdout.strip() or r.stderr.strip())
    out.append('image/' + name)


def dis(elf, a, b):
    return subprocess.run([str(PY), '-I', str(RD / 'poc/disannotate.py'), str(elf), a, b], capture_output=True, text=True, check=True).stdout.splitlines()


def between(lines, a, b):
    return [l for l in lines if a <= l[:8] <= b]


def wrap(lines, width=118):
    """put the annotation of an over-long annotated disassembly line on its own continuation line"""
    res = []
    for l in lines:
        if len(l) > width and '; ' in l:
            a, b = l.split('; ', 1)
            res += [a + ';', '            ' + b]
        else:
            res.append(l)
    return res


def span(lines, start, end):
    """lines from the first one starting with `start` up to (excluding) the first later one starting with `end`"""
    i = next(k for k, l in enumerate(lines) if l.startswith(start))
    j = next((k for k in range(i + 1, len(lines)) if lines[k].startswith(end)), len(lines))
    return lines[i:j]


# 1. the gate itself: bin/brmd5 reads the "expected" digest out of the uploaded file and compares it
asm = dis(R / 'bin/brmd5', '8768', '94c0')
code = ['; bin/brmd5  main() @ 0x8768: a file in /tmp turns the version lock off; verdict = flag file']
code += between(asm, '00008774', '0000878c')
code += ['; ...']
code += between(asm, '000087ac', '000087c8')
code += ['; bin/brmd5  checker() @ 0x8c9c -- after the last 16 bytes (unit-type line) were cut off:']
code += between(asm, '00008e70', '00008e9c')
code += ['; ... (/etc/WTI.unit and version-lock checks 0x8ea0-0x90bc omitted) ...']
code += between(asm, '000090c0', '00009114')
code += ['; ...']
code += between(asm, '0000917c', '000091a0')
hl = [i for i, l in enumerate(code, 1)
      if '=0x13080' in l or '=0x13084' in l or '<access>' in l or '<read>' in l or '<ftruncate>' in l
      or 'parseOK' in l or 'parseFAIL' in l
      or (l[:8].isdigit() and '0000917c' <= l[:8] <= '000091a0')]
hl += [i for i, l in enumerate(code, 1) if l[:8] in ('000090d4', '000090e8', '00009114')]  # MD5Init / MD5Update / MD5Final
render('1.png', 'rootfs/bin/brmd5 (ARM EABI5, 13,904 B): "expected" MD5 read from the uploaded file itself (0x8e88) and compared at 0x917c-0x91a0', code, hl)

# 2. the distribution file: trailer layout and the self-referential MD5 (real shell output, read-only)
n = FW.stat().st_size
sh = []
for label, c, note in (('sha256sum ' + FW.name, 'sha256sum "$1"', ''),
                       ('stat -c %s ' + FW.name, 'stat -c %s "$1"', ''),
                       ('tail -c 112 ' + FW.name + ' | xxd', 'tail -c 112 "$1" | xxd', ''),
                       ('head -c %d %s | md5sum' % (n - 32, FW.name), 'head -c %d "$1" | md5sum' % (n - 32), '# everything except the last 32 bytes = what brmd5 hashes'),
                       ('head -c %d %s | md5sum' % (n - 96, FW.name), 'head -c %d "$1" | md5sum' % (n - 96), '# control: without the last 96 bytes')):
    o = subprocess.run(['sh', '-c', c, 'sh', FW.name], cwd=FW.parent, capture_output=True, text=True).stdout.rstrip('\n')
    sh += ['$ ' + label] + o.split('\n') + ([note] if note else [])
hl = [i for i, l in enumerate(sh, 1) if '45 9a 7b 00' in l or l.startswith('459a7b00') or '7473a981' in l]
render('2.png', 'uimage_3352_128512_tsm_v8.13.img: 112-byte trailer behind the uImage; stored MD5 == MD5(file minus its last 32 bytes)', sh, hl)

# 3. what bin/server does with a file that brmd5 accepted
srv = dis(R / 'bin/server', '1439b4', '149000')
ztp = dis(R / 'bin/server', '338600', '338d00')
wfd = dis(R / 'bin/server', '327464', '328400')
crontab = (R / 'etc/crontab').read_text().split('\n')
code = ['; bin/server DoFirmwareUpgrade() @ 0x1439b4']
code += [l for l in srv if l[:8] in ('00146608', '0014660c', '00146678', '0014667c', '00146680', '00146684',
                                      '00146694', '00146698', '00146708', '0014670c', '00146710', '00146714')]
code += ['; bin/server ZTP / DHCP auto-upgrade: firmware download without TLS certificate check']
code += wrap([l for l in ztp if l[:8] == '0033895c'])
code += ['; rootfs/etc/crontab (factory image)']
code += ['%4d  %s' % (i, l) for i, l in enumerate(crontab, 1) if 'firm.sh' in l]
code += ['; bin/server Writefirmdotsh() @ 0x327464: the script it writes to /etc/firm.sh, line by line (address = string in bin/server)']
script = []  # (address, script line): format strings loaded into r1 -> snprintf() -> fwrite()
for l in wfd:
    if re.match(r'^[0-9a-f]{8}  movt +r1, ', l) and '; "' in l:
        addr, text = re.search(r'=(0x[0-9a-f]+); "(.*)"$', l).groups()
        for k, part in enumerate(text.split('<LF>')):
            if part:  # every format string ends with a newline: the empty last piece is not a line
                script.append((addr if k == 0 else '', part))
keep = ('rm -rf /flash2/flash_erase_out*', 'rm -rf /flash2/nanwrite_out*', 'kill $(cat /var/run/crond.pid)', 'rm /etc/firm.sh',
        'rm /etc/crontab', 'eraseall /dev/mtd0 > /ttterase.txt', 'cp /tmp/ramdisk1/image.binary1 /dev/mtd0',
        'flash_erase /dev/mtd8 0 0 > /dev/null 2>&1', 'nandwrite -q -b 1 -m /dev/mtd8 -p /tmp/ramdisk1/image.binary1',
        'init 6')
phase, noted = 'head', False
last_init6 = max(idx for idx, (_, t) in enumerate(script) if t == 'init 6')
for idx, (addr, text) in enumerate(script):
    if phase == 'head':
        if not text.startswith('# '):  # the "# ..." lines are optional comments (debug switch)
            code.append('        %-10s %s' % (addr, text))
        if text == 'fi' and script[idx - 1][1] == 'exit 1':
            phase = 'tail'
        continue
    if text in keep or (text == 'fi' and idx > last_init6):  # the two "fi" after "init 6" close else / if
        if not noted:
            code.append('        ; ... (write-loop scaffolding, "rm -rf" of log files, and FILESIZE -> four')
            code.append('        ;      fw_setenv bootcmd "nand read 90000000 00200000 <size>; bootm 0x90000000" lines omitted)')
            noted = True
        code.append('        %-10s %s' % (addr, text))
hl = [i for i, l in enumerate(code, 1) if any(k in l for k in (
    '<system>', 'curl %s', '/etc/crontab', 'grep -F', 'DOUBLECHECK=', 'eraseall', 'image.binary1 /dev/mtd0', 'nandwrite', 'init 6'))]
render('3.png', 'rootfs/bin/server (4,517,932 B): system("/bin/brmd5 ...") -> mv -> Writefirmdotsh() -> cron runs /etc/firm.sh as root', code, hl)


# 4/5. full-system emulation: the unmodified vendor /bin/brmd5 inside the booted vendor rootfs
raw = (RUN / 'guest.log').read_bytes().decode('latin1').replace('\r', '')
clean = re.sub(r'\x1b\[[0-9;]*m', '', raw).split('\n')
while clean and not clean[-1].strip():
    clean.pop()
(RUN / 'guest.clean.log').write_text('\n'.join(clean) + '\n')
lab1 = span(clean, '=== LAB 1', '--- /etc/crontab')
t2, t3, t4 = (span(clean, '=== TEST %d' % i, '=== TEST %d' % (i + 1)) for i in (2, 3, 4))
t5 = span(clean, '=== TEST 5', '=== LAB 3')
lab3 = span(clean, '=== LAB 3', '=== DONE')


def head(block):
    """test header + input line, hexdump omitted, then the verdict lines"""
    k = next(i for i, l in enumerate(block) if l.startswith('[lab] /bin/brmd5 exit code'))
    return block[:2] + ['        ... %d hexdump lines omitted ...' % (k - 2)] + block[k:]


KEY = ('exit code', 'parseOK.txt', 'parseFAIL.txt')
code = lab1 + head(t2) + t3
hl = [i for i, l in enumerate(code, 1) if l.startswith('=== TEST') or any(k in l for k in KEY) or l.startswith('00000050') or 'md5 of /bin/brmd5' in l]
render('4_emulation.png', 'Full-system QEMU (ARM virt, vendor rootfs, /bin/server running): unmodified vendor /bin/brmd5 on a tampered vs. a forged image', code, hl)

code = head(t4) + head(t5) + lab3
hl = [i for i, l in enumerate(code, 1) if l.startswith(('=== TEST', '=== LAB 3')) or any(k in l for k in KEY) or 'DOUBLECHECK=' in l or 'image.binary1' in l]
render('5_emulation.png', 'Same VM: version lock (v6.00 rejected, vX.XX accepted) and the firm.sh DOUBLECHECK pass on the forged image', code, hl)
print('\n'.join(out))
