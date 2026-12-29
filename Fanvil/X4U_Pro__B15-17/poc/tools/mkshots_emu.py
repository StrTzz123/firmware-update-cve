#!/usr/bin/env python3
"""Render the emulation screenshots (4_emulation.png, 5_emulation.png) from the recorded transcripts.
usage: mkshots_emu.py <report_dir>     (reads poc/evidence/*, writes image/*.png via tools/shot/shot.py)"""
import json, subprocess, sys
from pathlib import Path
RD = Path(sys.argv[1]); EV = RD / 'poc/evidence'; OUT = RD / 'image'
SHOT = str(Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py')

def render(name, title, lines, hl):
    spec = dict(output=str(OUT / name), lang='text', start_line=1, hl_lines=hl, title=title, code='\n'.join(lines) + '\n')
    r = subprocess.run([sys.executable, '-I', SHOT, '/dev/stdin'], input=json.dumps(spec), capture_output=True, text=True)
    print(name, 'rc=%d' % r.returncode, (r.stderr or r.stdout)[-160:].strip())

# ---- Level 2: vendor libota.so under qemu-arm ------------------------------------------------
tr = (EV / 'l2_qemu_user/transcript.txt').read_text(errors='replace').split('\n')
def block(image):
    """the recorded lines of one ota_check invocation ($ command ... exit status)"""
    i = next(k for k, l in enumerate(tr) if l.startswith('$ qemu-arm') and l.rstrip().endswith(image))
    j = next(k for k in range(i + 1, len(tr)) if tr[k].startswith('exit status:'))
    out = []
    for l in tr[i:j + 1]:
        if l.startswith('$ qemu-arm'):
            l = '$ qemu-arm -L <rootfs> ota_check ' + image + '      # ' + {
                't2': '2.47 MB of payload bytes changed, CRC32 fields left as shipped',
                't3': 'same bytes, CRC32 fields recomputed with poc/craft.py restamp()'}[image[:2]]
        else:
            l = l.replace('file   : _work/img/', 'file   : ')
        out.append(l)
    return out
L = ['; recorded transcript, poc/evidence/l2_qemu_user/transcript.txt (analysis server, 2026-12-29)',
     '; harness poc/ota_check.c: freestanding ARM, calls ONLY the firmware\'s unmodified /lib/libota.so (same checks as',
     '; ota_isValidTypeHdr / ota_ProgramBin / the unifirmware handler; the vendor image t1_vendor.z passes all of them)',
     tr[0].lstrip('# ').join(['# ', ''])] if False else ['# ' + tr[0].lstrip('# '), '# ' + tr[1].lstrip('# ')]
L.append('')
L += block('t2_tampered_stale_crc.z')
L.append('')
L += block('t3_tampered_restamped.z')
hl = [k for k, l in enumerate(L, 1) if ('REJECT' in l or 'RESULT' in l or 'rejected' in l or
      ('accepted' in l and ('BinHdr' in l or 'id=3 ' in l or '[B] entry' in l)))]
render('4_emulation.png', 'Level 2 (qemu-arm user mode): the firmware\'s own libota.so rejects the modified image with the shipped CRC32 and accepts it once the CRC32 fields are recomputed', L, hl)

# ---- Level 1: full-system QEMU --------------------------------------------------------------
t1 = (EV / 'l1_fullsystem_run3/console_during_upload.txt').read_text(errors='replace').split('\n')[:7]
L = ['; recorded on the analysis server 2026-12-29 (poc/emu/vm_poc.py, run 3); QEMU 10.2.1 -M virt,highmem=off -cpu cortex-a15,',
     '; Debian vmlinuz-6.1.0-50-armmp + the three vendor filesystems as initramfs, vendor /sbin/init -> XGUI (PID 300) on TCP 80',
     'vm pid 2422992 host port 52941',
     'rc init done: True after 23.3 s',
     'vendor web server up after 41.1 s: HTTP/1.0 200 OK',
     "$ GET /                                   (no cookie)          -> HTTP/1.0 200 OK, 19796 bytes, login page (<title>Login</title>), Set-Cookie: auth=0201a8c000000025",
     "$ GET /key==nonce?now=<ms>  HTTP/1.1     (cookie)             -> HTTP/1.1 200 OK, 16 bytes, body = 0201a8c000000027   [the nonce]",
     "$ POST /  encoded=admin:md5(admin:admin:0201a8c000000027)&CurLanguage=0&ReturnPage=%2F   (cookie auth=<nonce>)",
     '                                                              -> HTTP/1.0 200 OK, 588 bytes   [default credentials admin/admin accepted]',
     "$ GET /upgrade.htm                        (cookie)             -> HTTP/1.0 200 OK, 32122 bytes, contains the upload form FORM_SOFTWARE",
     '$ POST /upgrade.htm  multipart/form-data, part "System" = t3_tampered_restamped.z (33665556 bytes, sha256 76d66c91c96060e5c8824f21530cce3b55219affa02b962c0e57514a5ba50aec)',
     '                                                              -> HTTP/1.0 200 OK, 1448 bytes, 15.25 s   (Server: RapidLogic/1.1 = XGUI)',
     '',
     '# guest serial console while that POST was processed (vendor code output):']
L += ['    ' + x for x in t1 if x.strip()]
L += ['', '# control: the same POST without a session cookie',
      "$ POST /upgrade.htm  multipart part \"System\" = t1_vendor.z  (no cookie)   -> connection reset by the vendor server after 0.15 s, 0 bytes returned",
      '', '# guest shell afterwards (serial console): XGUI still running, no /userdata/upgraded marker because the flash step was not reached',
      '  300 root      0:23 {callManager} XGUI',
      '  (cat /userdata/upgraded) -> rc=1']
hl = [k for k, l in enumerate(L, 1) if ('default credentials' in l) or ('FORM_SOFTWARE' in l and '32122' in l) or ('1448 bytes' in l) or ('RCW_UPLD_ParseFileName' in l) or ('Software Upgrade Failed - cannot read partition table' in l) or ('cant get partition tables' in l) or ('connection reset' in l)]
render('5_emulation.png', 'Level 1 (full-system QEMU): vendor XGUI web UI, default login, upload of the CRC-restamped attacker image -> libota.so accepts the header and stops only at the missing NAND partition table', L, hl)
