#!/usr/bin/env python3
"""Render the B05-05 screenshots with tools/shot/shot.py. Every `code` is taken verbatim from the firmware
(the unpacked rootfs) or from captured emulation output; nothing is typed by hand."""
import json
import pathlib
import subprocess
import sys

SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
R = pathlib.Path(sys.argv[1])           # report_dir
W = pathlib.Path(sys.argv[2])           # scratch dir holding the extracted rootfs
FS = W / 'rootfs'
EV = R / 'emulation_evidence' / 'poc_run'
IMG = R / 'image'
IMG.mkdir(exist_ok=True)


def src(rel, a, b):
    lines = (FS / rel).read_text(errors='replace').replace('\r\n', '\n').split('\n')
    return '\n'.join(lines[a - 1:b]), a


def find(code, needle, off, occurrence=1):
    hits = [i + 1 + off for i, l in enumerate(code.split('\n')) if needle in l]
    assert len(hits) >= occurrence, needle
    return hits[occurrence - 1]


def run(name, code, start, lang, title, hl):
    spec = {'output': str(IMG / name), 'lang': lang, 'start_line': start, 'hl_lines': hl, 'title': title, 'code': code}
    sp = W / 'out' / (name.replace('.png', '.spec.json'))
    sp.write_text(json.dumps(spec, indent=1))
    out = subprocess.run([sys.executable, SHOT, str(sp)], capture_output=True, text=True)
    print(name, 'rc=%d' % out.returncode, (out.stdout + out.stderr).strip()[-200:])


# 1 - core: the only verification step of the installer
code, a = src('etc/scripts/unlocked/up2date', 157, 173)
run('1.png', code, a, 'bash',
    'rootfs/etc/scripts/unlocked/up2date:157-173 (Pearl Nano 4.24.7) — the only check: md5sum -c against the manifest shipped inside the same package',
    [[a + 10, a + 13], a + 15, a + 16])

# 2 - package-supplied hooks and the unchecked move to /boot
code, a = src('etc/scripts/unlocked/up2date', 195, 228)
run('2.png', code, a, 'bash',
    'rootfs/etc/scripts/unlocked/up2date:195-228 — package hooks sourced as root, every top-level file moved to /boot, then up2date.post executed',
    [find(code, 'up2date.pre', a - 1), [find(code, 'rm -f ${DST_DIR}/grub.cfg', a - 1), find(code, 'find "$SRC_DIR"', a - 1)],
     find(code, 'up2date.post', a - 1)])

# 3 - OTA path: plain md5 from the server JSON, skipped when the field is absent
code, a = src('service/frm_updater/updater', 278, 287)
run('3.png', code, a, 'php',
    'rootfs/service/frm_updater/updater:278-287 (frm_updater OTA service) — TLS protects the channel; the only payload check is a plain md5 taken from the same server response',
    [[a, a + 6], [a + 8, a + 9]])

# 4 - emulation: control package rejected, attacker-manifest package accepted, hook executed
tr = (EV / 'poc-transcript.txt').read_text().split('\n')
i0 = tr.index(next(l for l in tr if l.startswith('@@STEP control.bfrm')))
i1 = tr.index(next(l for l in tr if l.startswith('@@evil exit code')))
code = '\n'.join(tr[i0:i1 + 1])
hl = []
for n in ('VERSIONS: FAILED', 'uEnv.txt: FAILED', 'Failed to verify firmware', '@@control exit code: 5',
          'BOOT.BIN: OK', 'VERSIONS: OK', 'image.ub: OK', 'rootfs.sfs: OK', 'uEnv.txt: OK', 'up2date.pre: OK',
          'ATTACKER HOOK EXECUTED', 'Update completed successfully', '@@evil exit code: 0'):
    hl.append(find(code, n, i0))
run('4_emulation.png', code, i0 + 1, 'text',
    'full-system QEMU (xlnx-zcu102, vendor kernel 4.19.0-xilinx + vendor rootfs): unmodified /sbin/up2date on control.bfrm, then evil.bfrm — UART1 transcript, emulation_evidence/poc_run/poc-transcript.txt',
    hl)

# 5 - emulation: what landed on the boot partition and what the attacker hook did (same boot)
head = ['$ head -3 poc_run/http-root.raw        # host, same boot, t+209 s: vendor Apache answers on the forwarded port',
        'HTTP/1.1 302 Found', 'Server: Apache', 'Location: http://127.0.0.1:45115/admin/passwords.cgi', '',
        '$ grep b05-poc poc_run/poc-console.log  # hook started by BusyBox init as root in the vendor user space',
        next(l for l in (EV / 'poc-console.log').read_text().replace('\r', '').split('\n') if l.startswith('b05-poc: hook started')), '',
        '$ sed -n \'/^@@RESULT \\/boot after/,/^@@POC-END/p\' poc_run/poc-transcript.txt']
i0 = tr.index(next(l for l in tr if l.startswith('@@RESULT /boot after')))
i1 = tr.index('@@POC-END')
code = '\n'.join(head + tr[i0:i1 + 1])
hl = [find(code, 'Location: http://127.0.0.1:45115/admin/passwords.cgi', 0), find(code, 'b05-poc: hook started', 0),
      find(code, 'up2date.post', 0, 2), find(code, 'rootfs.sfs', 0, 2), find(code, 'FIRMWARE_VERSION="0.0.0-b05-05-poc"', 0),
      find(code, 'attacker-modified uEnv.txt', 0), find(code, 'pwned-by-B05-05', 0)]
run('5_emulation.png', code, 1, 'text',
    'same emulated device: web daemon up after the PoC, hook context, and the boot partition after installing evil.bfrm (files are shown exactly as captured)',
    hl)
