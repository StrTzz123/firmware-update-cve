#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py from the firmware's own files and the
captured transcripts (nothing is typed by hand).

usage: make_shots.py <extracted rootfs> <fullsystem transcript.txt> <qemu-user transcript.txt> <image dir> <tmp dir>
"""
import json, os, pathlib, re, struct, subprocess, sys

R, T1, T2, IMG, TMP = [pathlib.Path(p).resolve() for p in sys.argv[1:6]]
SHOT = pathlib.Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'
TMP.mkdir(parents=True, exist_ok=True)
IMG.mkdir(parents=True, exist_ok=True)
W = 120


def lines_of(path, lo, hi):
    return open(path, encoding='latin1').read().replace('\r', '').split('\n')[lo - 1:hi]


def numbered(path, lo, hi, hl):
    """Real file excerpt with its own line numbers."""
    return '\n'.join(lines_of(path, lo, hi)), lo, [[lo + h[0] - lo, lo + h[1] - lo] if isinstance(h, list) else h for h in hl]


def listing(elf, ranges):
    """Annotated llvm-objdump excerpt of real ARM code: [(lo, hi, comment)] -> text, start_line=1."""
    data = open(elf, 'rb').read()
    base = 0x8000 if data[16:18] == b'\x02\x00' else 0          # ET_EXEC (fixed base) vs ET_DYN
    out = []
    for lo, hi, note in ranges:
        asm = subprocess.run(['llvm-objdump', '-d', '--no-show-raw-insn', '--print-imm-hex',
                              '--start-address=0x%x' % lo, '--stop-address=0x%x' % hi, str(elf)],
                             capture_output=True, text=True).stdout
        out.append('; ---- %s 0x%x-0x%x' % (os.path.basename(elf), lo, hi))
        if note:
            out.append(';      ' + note)
        for line in asm.split('\n'):
            m = re.match(r'\s+([0-9a-f]+):\s+(.*)$', line)
            if not m:
                continue
            a = int(m.group(1), 16)
            ins = re.sub(r'\s+@ imm = .*$', '', m.group(2))
            ins = re.sub(r'<[^>]*\+0x[0-9a-f]+>', '', ins)
            lit = re.search(r'@ 0x([0-9a-f]+)$', ins)
            s = ''
            if lit and 'ldr' in ins:
                t = int(lit.group(1), 16)
                ins = ins[:lit.start()].rstrip()
                v = struct.unpack_from('<I', data, t - base)[0]
                off = v - base
                if 0 <= off < len(data):
                    e = data.find(b'\0', off, off + 60)
                    if e > off and all(32 <= c < 127 for c in data[off:e]):
                        s = '   ; -> "%s"' % data[off:e].decode()
                if not s:
                    s = '   ; -> 0x%08x' % v
            t = '%6x:  %s%s' % (a, ins.strip(), s)
            out.append(t[:W])
    return '\n'.join(out), 1


def shot(name, title, code, lang, start_line, hl):
    code = '\n'.join(l[:W] for l in code.rstrip('\n').split('\n'))
    spec = {'output': str(IMG / name), 'lang': lang, 'start_line': start_line, 'title': title, 'code': code}
    if hl:
        spec['hl_lines'] = hl
    sp = TMP / (name + '.json')
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, '-I', str(SHOT), str(sp)], capture_output=True, text=True)
    html = IMG / (name[:-4] + '.html')
    if html.exists():
        html.unlink()
    print(name, len(code.split('\n')), 'lines |', (r.stdout + r.stderr).strip().split('\n')[-1][:120])


apps = R / 'etc/init.d/onephone_apps'
httpd = R / 'etc/httpd.conf'
udev = R / 'etc/init.d/udev'
cgi = R / 'webroot/cgi-bin/ota-upgrade-cgi'
ota = R / 'lib/libota.so'

# 1 - vendor boot scripts: recovery branch and httpd configuration
code = ['#!/bin/sh -- lab concatenation of three vendor files (paths in the separators) --']
code += ['; ---- rootfs/etc/init.d/udev:14-28  (3 s key press at boot time -> /var/run/postdetect=1)']
code += ['%4d  %s' % (i, l) for i, l in enumerate(lines_of(udev, 14, 28), 14)]
code += ['; ---- rootfs/etc/init.d/onephone_apps:277-294  (S095onephone_apps, start)']
hl_a = len(code)
code += ['%4d  %s' % (i, l) for i, l in enumerate(lines_of(apps, 277, 294), 277)]
hl_b = len(code)
code += ['; ---- rootfs/etc/httpd.conf:1-2  (the only httpd configuration; default file of BusyBox httpd)']
code += ['%4d  %s' % (i, l) for i, l in enumerate(lines_of(httpd, 1, 2), 1)]
shot('1.png', 'Fanvil X7 firmware: recovery-mode branch etc/init.d/onephone_apps:279-288 and /etc/httpd.conf',
     '\n'.join(l[:W] for l in code), 'bash', 1,
     [[hl_a + 279 - 277 + 1, hl_a + 288 - 277 + 1], [hl_b + 3, hl_b + 3]])

# 2 - the CGI: no credential is read; the PID check is requested by the client (name=not_match)
rng = [(0x9204, 0x9230, 'main(): the only request data read - no HTTP_AUTHORIZATION / HTTP_COOKIE / REMOTE_USER'),
       (0x9250, 0x9274, 'query variables parsed: action, network, name (r7), section'),
       (0x92c4, 0x92e4, 'flag = (query variable "name" == "not_match") -> r6 -> 2nd argument of upgrade()'),
       (0x933c, 0x9370, 'mode "upgrade": upgrade(reboot = 0, pidcheck = r6)'),
       (0x9004, 0x9058, 'upgrade(): ota_isValidTypeHdr_fanvil(stdin, hdr, err, pidcheck) -> partition table'),
       (0x908c, 0x90c4, '        -> ota_ProgramApp() writes kernel + rootfs, ota_switchSides() activates'),
       (0x9124, 0x9130, '        -> system("reboot")')]
text, _ = listing(cgi, rng)
c2 = text.split('\n')
hl2 = [i + 1 for i, l in enumerate(c2) if re.match(r'\s+9(20[48c]|21[048]|22[28c]|92[c-f][048c]|930|936):', l)
       or '@plt>' in l and any(k in l for k in ('ota_isValidTypeHdr_fanvil', 'ota_flash_partition_get_table',
                                                'ota_ProgramApp', 'ota_switchSides', 'system'))]
shot('2.png', 'rootfs/webroot/cgi-bin/ota-upgrade-cgi (ARM, file offset = address - 0x8000): main() / upgrade()',
     text, 'text', 1, hl2)

# 3 - libota: the PID compare is conditional; everything else is CRC-32
rng = [(0x5240, 0x5248, 'ota_isValidTypeHdr_fanvil: wrapper + product id are read only if flag != 0'),
       (0x5278, 0x52d0, '  fopen("/etc/product"), fread(4), memcmp(product, image+0x3c, 4)'),
       (0x5318, 0x5388, '  otherwise: TypeHdr magic 0x7d9f8001, ota_CrcTypeHdr() == field, type <= 1'),
       (0x4d64, 0x4d8c, 'ota_ProgramApp: ota_ntoh_AppHdr + ota_CrcAppHdr(hdr) == hdr[0x90]'),
       (0x1f48, 0x1f58, 'ota_CrcAppHdr = bcm_crc32_noinv(0xffffffff, hdr, 0x90)   (CRC-32, no key)'),
       (0x2174, 0x2184, 'ota_CrcTypeHdr = bcm_crc32_noinv(0xffffffff, hdr, 8)'),
       (0x3d90, 0x3dd8, 'ota_isValidAppCrcs: kcrc / fcrc compare -> the only payload integrity gate')]
text, _ = listing(ota, rng)
c3 = text.split('\n')
hl3 = [i + 1 for i, l in enumerate(c3) if re.match(r'\s+(524[04]|5288|52a8|52[c-d]0|535[c]|536[c]|537[04]|4d7[08]|3da0|3dc[c]|3dd0):', l)]
shot('3.png', 'rootfs/lib/libota.so (sha256 75b09d86...): product-id compare and CRC-32 checks', text, 'text', 1, hl3)

# 4 / 5 - captured emulation output
t1 = open(T1, encoding='latin1').read()
t2 = open(T2, encoding='latin1').read()
l1 = t1.rstrip('\n').split('\n')
l2 = t2.rstrip('\n').split('\n')


def hl_of(lines, needles):
    return [i + 1 for i, l in enumerate(lines) if any(n in l for n in needles)]


shot('4_emulation.png', 'Full-system QEMU (qemu-system-arm virt, vendor rootfs, recovery mode): unauthenticated OTA CGI, real captures',
     t1, 'text', 1, hl_of(l1, ['401 Unauthorized', 'LISTEN      352/httpd', '/html:root:', 'PID not match (65656565)',
                              'PID not match (54575055)', '[5] POST', '[6] POST', '[7] POST', 'cannot read partition table...  (80',
                              '<- HTTP/1.0 200 OK  (80', '+ httpd -h /webroot']))
shot('5_emulation.png', 'qemu-user: vendor ota-upgrade-cgi + libota.so CRC gates on genuine, forged and stale images (real captures)',
     t2, 'text', 1, hl_of(l2, ['Software Upgrade Failed -PID not match (65656565)', 'Software Upgrade Failed -PID not match (54575055)',
                              '== forged.z', '== forged_stale_hdr.z', 'ota_isValidAppCrcs', 'libota>', 'APP file header bad crc',
                              'multipart(forged_inner.bin)', 'multipart(hdr_tampered', 'multipart(vendor_inner.bin)',
                              'Cannot write control block', 'differ in 30 bytes']))
