#!/usr/bin/env python3
"""Build the static screenshots from the REAL firmware files, via tools/shot/shot.py:
  1 = parentcgi entry point (session gate + upgrade()), 2 = platform.sh flash_section + platform_check_image,
  3 = dumpimage -c dispatcher and its two sysfs gates (fail-open).
usage: mkshots_static.py <rootfs> <image_dir> <shot.py> [<extra.png: platform.sh do_flash_mtd, not used by README>]
The image_dir must be given as an absolute path (shot.py requirement).
"""
import subprocess, sys, os, re
from pathlib import Path

RF = Path(sys.argv[1]); IMG = Path(sys.argv[2]); IMG.mkdir(parents=True, exist_ok=True)
SHOT = sys.argv[3]            # FirmwareUpdateAudit/tools/shot/shot.py
HERE = Path(__file__).resolve().parent


def dis(binary, start, end):
    out = subprocess.run([sys.executable, '-I', str(HERE / 'dis.py'), str(RF / binary), 'range', start, end],
                         capture_output=True, text=True, check=True).stdout
    lines = {}
    for l in out.splitlines():
        m = re.match(r'\s*([0-9a-f]+):\s+(\S+)\s+(.*?)\s*(;.*)?$', l)
        if m:
            lines[int(m.group(1), 16)] = (m.group(2), m.group(3), (m.group(4) or '').strip())
    return lines


def fmt(lines, addrs):
    res = []
    prev = None
    for a in addrs:
        if prev is not None and a != prev + 4:
            res.append('        ...')
        mn, ops, note = lines[a]
        res.append('%6x:  %-8s %-34s%s' % (a, mn, ops, ('   ' + note) if note else ''))
        prev = a
    return res


# ---------------------------------------------------------------- image 1: parentcgi
P = dis('www/cgi-bin/parentcgi', '40ec', '4150')
P.update(dis('www/cgi-bin/parentcgi', '4280', '4374'))
C = dis('usr/lib/libcomm_api.so', '8af8', '8c30')
l1 = []
l1.append('www/cgi-bin/parentcgi  (aarch64, stripped) -- CGI behind /cgi-bin/sys_mamage, handler at 0x4200')
l1.append(';; session-token check only runs when "macmanage authmac" answered OK (normal devices):')
l1 += fmt(P, [0x4280, 0x4284, 0x4288, 0x4294, 0x429c, 0x42a4, 0x42a8, 0x42b0, 0x42b4])
l1.append(';; opcode=5 + POST + reset=<n>  ->  upgrade(n):')
l1 += fmt(P, [0x42cc, 0x42d4, 0x42dc, 0x42e4, 0x42e8, 0x42f4, 0x42f8, 0x4328, 0x432c, 0x434c, 0x4350, 0x4358, 0x435c])
l1.append('')
l1.append('upgrade() @ 0x40ec -- the uploaded body is stored as-is and handed to sysupgrade:')
l1 += fmt(P, [0x40fc, 0x4100, 0x4104, 0x4108, 0x410c, 0x4110, 0x4114, 0x4118, 0x411c, 0x412c, 0x4130, 0x4134, 0x4138, 0x413c])
l1.append('')
l1.append('usr/lib/libcomm_api.so  save_queue_for_upload() @ 0x8ac0 -- CONTENT_LENGTH bytes of stdin -> file:')
l1 += fmt(C, [0x8b00, 0x8b1c, 0x8b28, 0x8b2c, 0x8b38, 0x8b3c, 0x8b44, 0x8b6c, 0x8b80, 0x8bd0, 0x8bdc, 0x8bf4, 0x8c08])
text1 = '\n'.join(l1)
print(text1)
hl1 = [i + 1 for i, l in enumerate(l1) if any(k in l for k in (
    'b.ne     #0x42cc', 'cbz      w0, #0x42cc', 'bl       #0x40ec', '<save_queue_for_upload>', '0x413c:', '<fread>', '<fwrite>'))]
spec1 = dict(output=str(IMG / '1.png'), lang='text', start_line=1, code=text1 + '\n', hl_lines=hl1,
             title='B02-03  www/cgi-bin/parentcgi 0x4280-0x435c + upgrade() 0x40ec-0x413c, libcomm_api.so save_queue_for_upload 0x8ac0 — upload stored unverified, sysupgrade launched')

# ---------------------------------------------------------------- image 2: platform.sh
src = (RF / 'lib/upgrade/platform.sh').read_text().splitlines()
lo, hi = 219, 330
text2 = '\n'.join(src[lo - 1:hi]) + '\n'
hl2 = [236, 241, 280, 282, [318, 327]]
spec2 = dict(output=str(IMG / '2.png'), lang='bash', start_line=lo, code=text2, hl_lines=hl2,
             title='B02-03  /lib/upgrade/platform.sh:219-330 — flash_section(): raw section -> partition; platform_check_image(): structure + "dumpimage -c" only')

# ---------------------------------------------------------------- image 3: dumpimage -c (the fail-open "check")
D = dis('usr/bin/dumpimage', '10878', '10948')
D.update(dis('usr/bin/dumpimage', 'e3a0', 'e468'))
l3 = []
l3.append('usr/bin/dumpimage (aarch64, QSDK 2016.01) -- "dumpimage -c <image>" = the only verification-like step')
l3.append(';; dispatcher @ 0x10878 (main: "-c" option @ 0x4e34 -> bl 0x10878, return value = exit code):')
l3 += fmt(D, [0x10884, 0x10888, 0x1088c, 0x10894, 0x10898, 0x108c8, 0x108cc, 0x108d0, 0x108b4, 0x108b8, 0x108bc, 0x108c0])
l3.append(';; gate 1 @ 0xe428: stat("/sys/sec_upgrade/sec_auth")  -> 1 if present, else perror + 0')
l3 += fmt(D, [0xe430, 0xe434, 0xe438, 0xe43c, 0xe440, 0xe444, 0xe450, 0xe454, 0xe458, 0xe45c])
l3.append(';; gate 2 @ 0xe3a0: open/read("/sys/devices/system/qfprom/qfprom0/authenticate") -> byte != \'0\'')
l3 += fmt(D, [0xe3ac, 0xe3b8, 0xe3bc, 0xe3c0, 0xe410, 0xe414, 0xe41c, 0xe3d0, 0xe3e0, 0xe404, 0xe3e8, 0xe3f0, 0xe3f4])
text3 = '\n'.join(l3) + '\n'
print(text3)
hl3 = [i + 1 for i, l in enumerate(l3) if any(k in l for k in (
    'cbz      w0, #0x108c8', 'cbz      w0, #0x108b4', 'mov      w19, w0', 'cmn      w0, #1', 'b.eq     #0xe410', 'mov      w0, #0', 'cmp      w0, #0x30', 'cset     w0, ne'))]
spec3 = dict(output=str(IMG / '3.png'), lang='text', start_line=1, code=text3, hl_lines=hl3,
             title='B02-03  /usr/bin/dumpimage 0x10878-0x108d0, 0xe428-0xe45c, 0xe3a0-0xe3f8 — "-c" returns 0 (check passed) when the secure-boot sysfs gates are absent/0')

# ---------------------------------------------------------------- optional: platform.sh write helper (not embedded in README)
if len(sys.argv) > 4:
    lo, hi = 88, 98
    text = '\n'.join(src[lo - 1:hi]) + '\n'
    specx = dict(output=sys.argv[4], lang='bash', start_line=lo, code=text, hl_lines=[93, 94, 97],
                 title='B02-03  /lib/upgrade/platform.sh:88-98 — do_flash_mtd(): dd ... | mtd write, nothing is verified before the write')
    specs = (spec1, spec2, spec3, specx)
else:
    specs = (spec1, spec2, spec3)

for sp in specs:
    spf = IMG / (Path(sp['output']).stem + '.spec.json')
    spf.write_text(__import__('json').dumps(sp, ensure_ascii=False))
    r = subprocess.run([sys.executable, str(SHOT), str(spf)], capture_output=True, text=True)
    print(Path(sp['output']).name, 'rc=', r.returncode, (r.stdout + r.stderr).strip()[:300])
    spf.unlink(missing_ok=True)
    html = Path(sp['output']).with_suffix('.html')
    html.unlink(missing_ok=True)
