#!/usr/bin/env python3
"""B05-21: build the shot.py specs for image/1..5.png from real listings / captured output.
usage: make_shots.py <report_dir> <work_dir>      (writes <work>/shotspec/*.json and the text files)"""
import json
import subprocess
import sys
from pathlib import Path

rd, w = Path(sys.argv[1]), Path(sys.argv[2])
r = w / 'rootfs'
py = str(Path.home() / '.conda/envs/iotverify/bin/python')
shots, specs = w / 'shots', w / 'shotspec'
shots.mkdir(exist_ok=True)
specs.mkdir(exist_ok=True)


def listing(binary, a0, a1):
    out = subprocess.run([py, '-I', str(w / 'scripts/dis.py'), str(binary), '0x%x' % a0, '0x%x' % a1],
                         capture_output=True, text=True, check=True).stdout
    lines = [l.rstrip() for l in out.splitlines() if l.strip()]
    return lines


def hl(lines, a0, a1):
    """1-based [first, last] line index whose address field is within [a0, a1]."""
    idx = [i + 1 for i, l in enumerate(lines) if l[:8].isalnum() and a0 <= int(l[:8], 16) <= a1]
    return [idx[0], idx[-1]] if idx else []


def spec(name, title, lines, hl_lines):
    text = '\n'.join(lines) + '\n'
    m = max(len(l) for l in lines)
    (shots / (name + '.txt')).write_text(text)
    (specs / (name + '.json')).write_text(json.dumps({
        'output': str((rd / 'image' / (name + '.png')).resolve()), 'lang': 'text', 'start_line': 1,
        'hl_lines': hl_lines, 'title': title, 'code': text}))
    print('%s: %d lines, max %d chars, hl=%s' % (name, len(lines), m, hl_lines))


lib = r / 'lib/libglobals.so'
cgi = r / 'usr/www/root/manage.cgi'

# 1 - the only integrity step: unkeyed MD5 against a value stored in the same image
l1 = listing(lib, 0x54272, 0x54318)
spec('1', 'lib/libglobals.so (v5.0.G4) fitImageCheck() helper 0x54272-0x54316: the only integrity test is an '
     'UNKEYED MD5 of each sub-image compared with hash@1/value stored in the same FIT - no key, no signature',
     l1, [hl(l1, 0x542ce, 0x5430c)])

# 2 - checkCodeImage: the whole gate
l2 = listing(lib, 0x3cb60, 0x3cbf8)
spec('2', 'lib/libglobals.so checkCodeImage() 0x3cb60-0x3cbf6: device release info + board id + fitFileCheck(); '
     'returns NULL (accept) / an error text - no cryptographic verification anywhere',
     l2, [hl(l2, 0x3cb70, 0x3cb76), hl(l2, 0x3cbc8, 0x3cbe0), hl(l2, 0x3cbe4, 0x3cbf2)])

# 3 - manage.cgi install sequence
l3 = listing(cgi, 0x1a648, 0x1a6b4)
spec('3', 'usr/www/root/manage.cgi 0x1a648-0x1a6b0 (Query.re_firm): copy -> checkCodeImage(fit.itb.new,1) -> '
     'remove(fit.itb) -> rename(): the vendor check is the only gate before the boot image is replaced',
     l3, [hl(l3, 0x1a67e, 0x1a688), hl(l3, 0x1a68a, 0x1a694), hl(l3, 0x1a6a0, 0x1a6aa)])

# 4 - Level 2 transcript (qemu-user)
t4 = (w / 'usermode.txt').read_text().splitlines()
keep, hl4 = [], []
for l in t4:
    if l.startswith('bash ') or l.startswith('sed ') or l.startswith('time bash'):
        continue
    keep.append(l)
    if ('forged.itb -> checkCodeImage' in l or 'forged_blobs.itb -> checkCodeImage' in l
            or 'forged_stale_md5.itb -> checkCodeImage' in l or 'forged_blobs.itb -> fitFileCheck' in l
            or 'forged.itb -> fitFileCheck' in l or 'accepted for' in l):
        hl4.append(len(keep))
# drop the last (duplicated) vendor sweep block lines if any: keep single trailing blank
while keep and keep[-1] == '':
    keep.pop()
spec('4', 'Level 2, qemu-arm user mode: vendor /lib/libglobals.so checkCodeImage() judging the vendor image and '
     'forged (unsigned) images - real transcript of poc/run_usermode.sh', keep, hl4)

# 5 - Level 1 transcript (full system)
c_f = (w / 'vmout/forged/console.log').read_text(errors='replace').replace('\r', '').splitlines()
c_v = (w / 'vmout/vendor/console.log').read_text(errors='replace').replace('\r', '').splitlines()


def cut(lines, a, b):
    i = next(k for k, l in enumerate(lines) if l.startswith(a))
    j = next(k for k, l in enumerate(lines) if k > i and l.startswith(b))
    return lines[i:j]


f1 = cut(c_f, '=== LAB 1', '=== LAB 2')
f2 = [l for l in cut(c_f, '=== LAB 2', '=== LAB 3') if l.startswith('tcp')]
f3 = cut(c_f, '=== LAB 3', '=== LAB 4')
h = (w / 'vmout/forged/http_poc.txt').read_text().splitlines()
h_head = [l for l in h[:12] if l.strip()]
h_body = [l for l in h[12:] if l.strip()]
v1 = [l for l in cut(c_v, '=== LAB 1', '=== LAB 2') if l.startswith('ls:') or "can't open" in l]
v3 = [l for l in cut(c_v, '=== LAB 3', '=== LAB 4') if 'forged.itb' in l]
hv = (w / 'vmout/vendor/http_poc.txt').read_text().splitlines()[:1]
l5 = (['# boot 1/2 - FORGED image rootfs on qemu-system-arm -M virt (vendor userland, Debian armmp kernel);',
       '# guest serial console, verbatim (lab annotations start with "#"):']
      + f1 + [''] + f2 + [''] + f3
      + ['# host: curl -i http://127.0.0.1:44265/b05_21_poc.txt   (127.0.0.1:44265 -> guest :80)']
      + h_head + [''] + h_body + ['']
      + ['# boot 2/2 - CONTROL: unmodified vendor rootfs, same observer; guest console, verbatim:']
      + v1 + v3
      + ['# host: curl -i http://127.0.0.1:33739/b05_21_poc.txt'] + hv)
hl5 = [i + 1 for i, l in enumerate(l5)
       if ('uid=0' in l or 'forged.itb -> checkCodeImage' in l or l.startswith('HTTP/1.1 200') or '404 Not Found' in l
           or "can't open" in l)]
spec('5', 'Level 1, full-system QEMU: forged firmware rootfs booted - payload runs as root at boot, vendor mini_httpd '
     'serves the injected file, vendor checkCodeImage() accepts the forged image; control boot of the vendor rootfs',
     l5, hl5)
