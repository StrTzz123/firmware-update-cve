#!/usr/bin/env python3
"""Render the report screenshots from real captured text (disassembly listing, run transcripts).
usage: python3 -I make_shots.py --dis <dis_write_image.txt> --run <run dir> --forge <forge.log> --qemu <qemu-user log> --image <image dir>
"""
import argparse, json, os, re, subprocess, sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument('--dis', required=True)
ap.add_argument('--run', required=True)
ap.add_argument('--forge', required=True)
ap.add_argument('--qemu', required=True)
ap.add_argument('--image', required=True)
a = ap.parse_args()
SHOT = str(Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py')
img = Path(a.image)
img.mkdir(parents=True, exist_ok=True)

DIS = {}
for line in Path(a.dis).read_text().splitlines():
    m = re.match(r'([0-9a-f]{8})\s+(.*)$', line)
    if m:
        DIS[int(m.group(1), 16)] = m.group(2)


def ins(addr, note=None):
    """one real instruction line from the capstone listing, trimmed to <= 112 columns"""
    raw = re.sub(r'\s+', ' ', DIS[addr])
    parts = raw.split(' ; ')
    ops, cm = parts[0], ' ; '.join(parts[1:])
    plt = re.search(r'<\w+@plt>', cm)
    text = '%08x  %s' % (addr, ops) + ((' ; ' + plt.group()) if plt else '')
    if note is None:
        q = re.search(r'"(.*)"', cm)
        s = re.search(r'SL\+0x[0-9a-f]+=(0x[0-9a-f]+)', cm)
        if q:
            note = (s.group(1) + ' ' if s else '') + '"' + q.group(1) + '"'
        elif s:
            note = s.group(1)
        else:
            return text
    return (text + ' ' * max(1, 44 - len(text)) + '; ' + note)[:112]


def render(name, title, lines, hl):
    spec = dict(output=str((img / name).resolve()), lang='text', start_line=1, title=title,
                hl_lines=[[lines.index(x) + 1, lines.index(x) + 1] if isinstance(x, str) else x for x in hl], code='\n'.join(lines))
    for l in lines:
        assert len(l) <= 114, (len(l), l)
    sp_ = Path(a.image).resolve().parent / '_work' / 'specs'
    sp_.mkdir(parents=True, exist_ok=True)
    sf = sp_ / (name + '.json')
    sf.write_text(json.dumps(spec))
    r = subprocess.run([sys.executable, SHOT, str(sf)], capture_output=True, text=True)
    html = Path(spec['output'] + '.html')
    if html.exists():
        html.unlink()
    html2 = img / (Path(name).stem + '.html')
    if html2.exists():
        html2.unlink()
    print(name, [x for x in r.stdout.splitlines() if 'WROTE' in x], r.stderr.strip()[-200:])


def idx(prefix):
    return [i + 1 for i, l in enumerate(L) if prefix in l]


# ---------------- 1: key de-obfuscation routine + hard-coded blobs ----------------
L = [
    '; INSYS icom MoRoS 2.12.22  lib/libmoros.so (ELF32 LSB ARM, PIC; vaddr == file offset)',
    '; sub_68e98(dst=r0, src=r1, len=r2) - key de-obfuscation, called by cgi_c_update (ARM, capstone)',
    '00068e98  str      lr, [sp, #-4]!',
    '00068e9c  mov      ip, #0',
    '00068ea0  mov      lr, #0x78',
    '00068ea4  b        #0x68eb8',
    '00068ea8  ldrb     r3, [ip, r1]            ; src[i]',
    '00068eac  eor      lr, lr, r3              ; prev ^= src[i]   (prev starts at 0x78)',
    '00068eb0  strb     lr, [ip, r0]            ; dst[i] = prev',
    '00068eb4  add      ip, ip, #1',
    '00068eb8  cmp      ip, r2',
    '00068ebc  blt      #0x68ea8',
    '00068ec0  mov      r3, #0',
    '00068ec4  strb     r3, [r0, ip]            ; NUL terminator',
    '00068ec8  pop      {pc}',
    ';',
    '; the 16-byte obfuscated blobs shipped in lib/libmoros.so and what they decode to',
    '; (executed: vendor sub_68e98 under Unicorn, see poc/forge_config.py --unicorn)',
    'file 0x0d5b54  15 18 47 07 56 5b 01 4e 11 10 13 14 04 44 08 57   -> "mu25c89wfvequ19n"  type c (config)',
    'file 0x0d5e8c  1a 03 08 0a 06 12 43 71 36 1c 07 18 18 50 6e 33   -> "baicew4Esohph8Ve"  type e (ExtApp)',
]
L = [l.replace('  ', '  ') for l in L]
hl = idx('00068eac') + idx('00068eb0') + idx('file 0x0d5b54') + idx('file 0x0d5e8c')
# real listing text for the instruction lines (keeps them faithful to the capstone output)
for i, l in enumerate(L):
    m = re.match(r'([0-9a-f]{8})\s', l)
    if m and int(m.group(1), 16) in DIS:
        ops = re.sub(r'\s+', ' ', DIS[int(m.group(1), 16)]).split('  ; ')[0]
        cm = l.split(';', 1)[1] if ';' in l else ''
        L[i] = ('%s  %s' % (m.group(1), ops)).ljust(50) + ('; ' + cm.strip() if cm.strip() else '')
render('1.png', 'lib/libmoros.so: sub_68e98 (0x68e98) and the hard-coded key blobs at 0xd5b54 / 0xd5e8c', L, hl)

# ---------------- 2: cgi_c_update type 'c' branch ----------------
L = [
    '; lib/libmoros.so  cgi_c_update (upload), branch for WWW_message == "c" (configuration file)',
    ins(0xb902c), ins(0xb9030), ins(0xb9034, 'the 16 obfuscated key bytes at 0xd5b54'),
    ins(0xb9038, 'len = 16'), ins(0xb903c), ins(0xb9040, 'dst = stack buffer'),
    ins(0xb9044, 'de-obfuscate -> "mu25c89wfvequ19n"'),
    ins(0xb904c, '"/cramfs/openssl bf -in /tmp/update/image -out /tmp/z -d -k %s"'), ins(0xb9050), ins(0xb9054), ins(0xb9058), ins(0xb905c),
    ins(0xb9060), ins(0xb9068, 'the ONLY check: decryptable with the hard-coded key?'),
    ins(0xb906c), ins(0xb9070), ins(0xb9074),
    ins(0xb9078), ins(0xb907c), ins(0xb9080),
    ins(0xb9088), ins(0xb908c),
    ins(0xb9094, 'MD5 of the decrypted file, computed by the device'),
    ';',
    '; same function, type "e" (extension application): 0xb90a4/0xb90b4 use the blob at 0xd5e8c -> "baicew4Esohph8Ve"',
]
hl = idx('000b9044') + idx('000b904c') + idx('000b9068') + idx('000b9094')
render('2.png', 'lib/libmoros.so: cgi_c_update config branch 0xb902c-0xb9094 - decrypt with the hard-coded key', L, hl)

# ---------------- 3: cgi_c_write_image type 'c' branch + boot-time apply ----------------
L = [
    '; lib/libmoros.so  cgi_c_write_image (confirm page), after getenv("WWW_type") == "c"',
    ins(0xb9580, '"/usr/bin/md5sum -c /tmp/update/image.md5 > /dev/null 2>&1"'), ins(0xb9588, 'md5 file was written by the device itself (0xb9094)'),
    '; ...',
    ins(0xb98f8), ins(0xb9900), ins(0xb9908, 'read magic of the uploaded config'),
    ins(0xb9954, 'read magic of this device'), ins(0xb99ac),
    ins(0xb99b8, 'strstr(): "FORC" in the magic skips this match'),
    ins(0xb9a74), ins(0xb9a7c), ins(0xb9a80), ins(0xb9a88),
    ins(0xb9a8c, 'sub_6772c = file copy: .htpasswd -> htpasswd_changed'),
    ins(0xb9aa0), ins(0xb9aa4),
    ';',
    '; usr/bin/startup_moros (vendor boot script) - what the next boot does with /etc_flash',
    '    62  cp -a /etc_flash/* /etc/',
    '    65  if [ -e /etc/htpasswd_changed ] ; then',
    '    66      cp /etc/htpasswd_changed /var/web/.htpasswd',
    '    67  else',
    '    71      cp /etc/htpasswd_moros /var/web/.htpasswd',
]
hl = idx('000b9a74') + idx('000b9a7c') + idx('000b9a80') + idx('000b9a88') + idx('000b9a8c') + idx('000b9aa0') + idx('    62') + idx('    66')
render('3.png', 'lib/libmoros.so: cgi_c_write_image 0xb9a74-0xb9aa0 replaces /etc_flash; startup_moros applies it at boot', L, hl)

# ---------------- 4: full-system emulation transcript ----------------
tr = [re.sub(r'\s+', ' ', l.strip()) for l in (Path(a.run) / 'transcript.txt').read_text().splitlines() if l.strip() and not l.startswith('    $')]
keep = ['01_get_noauth', '02_get_default_creds', '03a_upload_file_only', '04_confirm_write_image', '05_apply_default_creds', '06_apply_attacker_creds']
L = ['; full-system QEMU (qemu-system-arm virt, cortex-a15 TCG, Linux 6.1.149 + OABI compat, RAM MTD), stock',
     '; MoRoS 2.12.22 userland: vendor /init, startup_moros, thttpd, libmoros.so - unmodified. Host-side transcript:',
     '; (curl against the forwarded LAN port, device address 192.168.1.1:80)']
for l in tr:
    if any(k in l for k in keep) or l.startswith('[') and ('---' in l):
        L.append(l[:112])
console = (Path(a.run) / 'console.log').read_bytes().decode('latin1').replace('\r', '')
def section(tag_start, tag_end):
    i = console.index(tag_start)
    j = console.index(tag_end, i)
    return [x for x in console[i:j].splitlines() if x.strip()]
L += [';', '; guest serial console (root observer), before the request:']
L += [x[:112] for x in section('=== GUEST BEFORE ===', '=== GUEST BEFORE END ===')]
L += [';', '; ... after POST type=c to /cgi_c_write_image:']
L += [x[:112] for x in section('=== GUEST AFTER ===', '=== GUEST AFTER END ===')]
L += [';', '; startup_moros lines 62/65-66 applied in the running guest, then the two credential checks above:']
L += [x[:112] for x in section('=== GUEST APPLY', '=== GUEST APPLY END ===') if 'ppp/' not in x]
L = [re.sub(r'/home/\S+/', '', l) for l in L]
hl = idx('02_get_default_creds') + idx('04_confirm_write_image') + idx('root:$1$3T4') + idx('attacker:kZJV') + idx('05_apply_default_creds') + idx('06_apply_attacker_creds')
render('4_emulation.png', 'Full-system QEMU: default credentials, forged config accepted by cgi_c_write_image, /etc_flash replaced', L, hl)

# ---------------- 5: qemu-user + Unicorn: keys, vendor openssl, Monitoring package ----------------
L = ['; Level 2 (qemu-arm user mode + Unicorn) on the server, vendor binaries from the firmware:']
for f in (a.forge, a.qemu):
    L += [re.sub(r'/home/\S+?/_work/', '<work>/', l.rstrip())[:112] for l in Path(f).read_text().splitlines() if l.strip()]
hl = idx('unicorn sub_68e98') + idx('[*] device-side decrypt') + idx('$ qemu-arm') + idx('1f8b0800') + idx('app.init')
render('5.png', 'qemu-arm + Unicorn: vendor key routine, vendor openssl decrypts forged config and Monitoring package', L, hl)
