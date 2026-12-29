#!/usr/bin/env python3
"""Make the evidence transcript of a full-system run (real lines only) and the matching screenshot.

usage: mktranscript.py <run_dir> <spec.json> <out.txt>
  <run_dir>  output directory of vm.py (console.log, upload.headers, upload.body, result.json)
  <spec.json> screenshot spec written for tools/shot/shot.py (code = the transcript)
Lines are copied verbatim from the logs; dropped stretches are marked "(... n lines skipped ...)".
"""
import hashlib, json, re, sys
from pathlib import Path

run = Path(sys.argv[1]); spec = Path(sys.argv[2]); out = Path(sys.argv[3])
res = json.loads((run / 'result.json').read_text())
console = (run / 'console.log').read_bytes().decode('latin1').replace('\r', '').splitlines()
img = Path(res['upload_image']).read_bytes()
UBI = (3184372, 29622272); UB = (2579040, 605104)

def padded_md5(off, size):
    d = img[off:off + size]
    return hashlib.md5(d + b'\0' * ((-size) % 2048)).hexdigest()

lines = []
hl = []
def add(s, mark=False):
    lines.append(s)
    if mark: hl.append(len(lines))

hdr = (run / 'upload.headers').read_text().splitlines()
body = (run / 'upload.body').read_text().strip()
add('# host: PoC request sent to the emulated device (no cookie / session token)')
add('#   $ %s' % ' '.join(['curl', '-F', "'file=@%s;type=application/octet-stream'" % Path(res['upload_image']).name,
                          'http://127.0.0.1:%d/cgi-bin/sys_mamage?opcode=5&reset=%s' % (res['host_port'], res['reset'])]))
add('#   image sha256 %s (%d bytes)' % (res['upload_sha256'], res['upload_size']))
for h in hdr:
    if h.startswith('HTTP/1.1 200') or h.startswith('Server:') or h.startswith('Content-Length'): add('#   < ' + h)
add('#   < ' + body, True)
add('# guest: vendor firmware booted in qemu-system-aarch64 -M virt; serial console (verbatim):')

want = [
    (re.compile(r"LAB:\s+'macmanage authmac' prints"), True),
    (re.compile(r'LAB:\s+sysfs secure-boot nodes'), True),
    (re.compile(r'LAB-SYSUPGRADE: vendor /sbin/sysupgrade invoked'), True),
    (re.compile(r'^Sending TERM to remaining processes'), False),
    (re.compile(r'^LAB-FILE: /tmp/upgrade_sw\.bin complete'), True),
    (re.compile(r'^Performing system upgrade'), True),
    (re.compile(r'LAB-FLASH mtd invoked, argv: -e /dev/mtd0 '), False),
    (re.compile(r'LAB-FLASH mtd stdin: 573440'), False),
    (re.compile(r'^Flashed sbl1-'), False),
    (re.compile(r'LAB-FLASH mtd invoked, argv: -e /dev/mtd8 '), True),
    (re.compile(r'LAB-FLASH mtd stdin: 606208'), True),
    (re.compile(r'LAB-FLASH vendor mtd exit=1: Could not open mtd device: /dev/mtd8'), False),
    (re.compile(r'^Flashed u-boot-'), True),
    (re.compile(r'LAB-FLASH ubiformat invoked'), True),
    (re.compile(r'LAB-FLASH ubiformat -f '), True),
    (re.compile(r'LAB-FLASH vendor ubiformat exit=255'), False),
    (re.compile(r'^Flashed ubi-'), True),
    (re.compile(r'^Upgrade completed'), True),
    (re.compile(r'^Rebooting system'), False),
    (re.compile(r'reboot: Restarting system'), False),
]
start = max(i for i, l in enumerate(console) if l.startswith('LAB: READY'))
skipped = 0
for l in console:
    # device state lines are printed by the lab script just before READY
    if re.search(r"LAB:\s+'macmanage authmac' prints|LAB:\s+sysfs secure-boot nodes", l):
        add('    ' + l, True)
add('    (... vendor boot output skipped ...)')
for l in console[start + 1:]:
    if l.startswith('LAB-PS') or l.startswith('hexdump:') or 'unknown operand' in l or re.search(r'records (in|out)|bytes \(', l):
        continue
    hit = [m for rx, m in want if rx.search(l)]
    if hit:
        if skipped: add('    (... %d console lines skipped ...)' % skipped); skipped = 0
        add('    ' + l, hit[0])
    else:
        skipped += 1
if skipped: add('    (... %d console lines skipped ...)' % skipped)
add('# host: reference digests computed from the uploaded file')
add('#   forged "ubi" section  (rootfs, data @%d, %d bytes)            md5 %s' % (UBI[0], UBI[1], hashlib.md5(img[UBI[0]:UBI[0] + UBI[1]]).hexdigest()), True)
add('#   forged "u-boot" section (%d bytes, dd conv=sync pads to 2048)  md5 %s' % (UB[1], padded_md5(*UB)), True)
text = '\n'.join(l[:150] for l in lines) + '\n'
out.write_text(text)
s = json.loads(spec.read_text())
s['code'] = text
s['hl_lines'] = hl
spec.write_text(json.dumps(s, ensure_ascii=False))
print(text)
