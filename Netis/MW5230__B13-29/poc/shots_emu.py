#!/usr/bin/env python3
"""B13-29: render the emulation screenshots from the REAL captured console output.

usage: shots_emu.py <report_dir> <_work dir>
inputs (written by poc/emu/run_vm.py):
  <_work>/vm_vendor/console.txt      serial console, vendor rootfs, PoC run  (CR removed)
  <_work>/vm_vendor/flash_after.txt  host-side check of the emulated flash content
  <_work>/vm_evil/console.txt        serial console, rootfs extracted from the crafted image
outputs image/3_emulation.png, image/4_emulation.png, image/5_emulation.png
"""
import json, re, subprocess, sys
from pathlib import Path

rd, work = Path(sys.argv[1]), Path(sys.argv[2])
img = rd / 'image'
img.mkdir(exist_ok=True)
shot = str(rd.parents[1].parent / 'tools/shot/shot.py')


def grep(path, pattern, extra=()):
    """Real `grep -E` over the captured console (so the command shown in the title is the truth)."""
    return subprocess.run(['grep', '-E', *extra, pattern, str(path)], capture_output=True, text=True).stdout.rstrip('\n').split('\n')


def block(lines, begin, end):
    b = next(i for i, l in enumerate(lines) if begin in l)
    e = next(i for i, l in enumerate(lines) if i >= b and end in l)
    return lines[b:e + 1]


vendor = (work / 'vm_vendor_final/console.txt').read_text(errors='replace').split('\n')
vlines = [l.rstrip('\r') for l in vendor]

# ---- image 3: vendor checkupfile accepts the crafted image (console transcript, unfiltered block)
try:
    blk0 = block(vlines, '=== B13POC1 begin ===', '=== B13POC1 done ===')
except StopIteration:   # stage script stopped early (helper-script bug): take the block up to the last PoC line
    b = next(i for i, l in enumerate(vlines) if '=== B13POC1 begin ===' in l)
    e = max(i for i, l in enumerate(vlines) if i > b and l.startswith('[PoC]'))
    blk0 = vlines[b:e + 1]
blk = [l for l in blk0 if l.strip()]
text3 = '\n'.join(['# qemu-system-mips serial console (ttyS0) of the emulated router running the vendor V2.2.39550 userland;',
                   '# output of `sh /lab/poc1.sh` typed at the vendor console shell (verbatim lines %d-%d of the console log)' % (vlines.index(blk[0]) + 1, vlines.index(blk[-1]) + 1)] + blk) + '\n'
hl3 = [3 + i for i, l in enumerate(blk) if re.search(r'checkupfile rc=0|ATTACKER-CRAFTED|ORIGINAL vendor|byte-identical', l)]

# ---- image 4: web upload -> cgitest.cgi -> checkupfile -> update_main (console lines from the POST onwards)
p4 = r'content_length|put_file=|md5:|igdmptd|factory|CHECK_UUID_FILE|stHeader->len|update_main |burn Addr|signature|Open device|erase device|write [0-9]+ to flash|wrote success|Kill_flag|reboot: Restarting|exiting Boa'
con = work / 'vm_vendor_final/console.txt'
first = next(i for i, l in enumerate(vlines) if 'content_length:10350576' in l) + 1
tail = subprocess.run(['tail', '-n', '+%d' % first, str(con)], capture_output=True, text=True).stdout
lines4 = [l for l in subprocess.run(['grep', '-E', p4], input=tail, capture_output=True, text=True).stdout.rstrip('\n').split('\n') if l]
flash = []
text4 = '\n'.join(['$ L=$(grep -n content_length:10350576 vm_vendor_final/console.txt | cut -d: -f1)   # vendor firmware, serial console',
                   '$ tail -n +$L vm_vendor_final/console.txt | grep -E "' + chr(92),
                   '    "%s"' % p4] + ['   ' + l for l in lines4]) + '\n'
hl4 = []
for i, l in enumerate(lines4):
    if re.search(r"I's not igdmptd|CHECK_UUID_FILE=0len=10350416|update_main 134|write [0-9]+ to flash|wrote success|reboot: Restarting", l):
        hl4.append(i + 4)

# ---- image 5: booting the crafted image + negative control
ev = [l.rstrip('\r') for l in (work / 'vm_evil/console.txt').read_text(errors='replace').split('\n')]
pwn = [l for l in ev if 'B13-29-PWNED' in l or 'uid=0(' in l]
blk5 = [l for l in block(ev, '=== B13POC3 begin ===', '=== B13POC3 done ===') if l.strip()]
text5 = '\n'.join(['# serial console of qemu-system-mips booting the rootfs extracted from the attacker-crafted image evil.bin;',
                   '# /etc/profile lines added by the attacker run as root at every boot (first lines), then `sh /lab/poc3.sh`:'] +
                  pwn[:3] + ['', '# ---'] + blk5) + '\n'
hl5 = [3 + i for i in range(min(3, len(pwn)))]
off = 3 + min(3, len(pwn)) + 2
hl5 += [off + i for i, l in enumerate(blk5) if re.search(r'PWNED|uid=0|rc=0', l)]

specs = [(3, text3, hl3, 'Emulation (full-system QEMU, qemu-system-mips -M malta, vendor rootfs): vendor /tmp/checkupfile returns rc=0 for the attacker-crafted image exactly as for the original one'),
         (4, text4, sorted(set(hl4)), 'Emulation: unauthenticated POST of the crafted image to /cgi-bin-igd/put_file.cgi -> boa/cgitest.cgi -> checkupfile -> update_main erases + writes it to the emulated flash'),
         (5, text5, sorted(set(hl5)), 'Emulation: crafted image boots and runs the attacker lines as root; the vendor checkupfile also returns rc=0 for three single-byte-modified variants (negative controls)')]
for n, code, hl, title in specs:
    (work / ('shot%d_src.txt' % n)).write_text(code)
    (work / ('shot%d.json' % n)).write_text(json.dumps(dict(output=str(img / ('%d_emulation.png' % n)), lang='text', start_line=1,
                                                          hl_lines=hl, title=title, code=code)))
    r = subprocess.run([sys.executable, shot, str(work / ('shot%d.json' % n))], capture_output=True, text=True)
    print(n, r.returncode, r.stdout.strip()[-120:], r.stderr.strip()[-300:])
