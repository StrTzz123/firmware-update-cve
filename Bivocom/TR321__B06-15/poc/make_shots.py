#!/usr/bin/env python3
"""B06-15 Bivocom TR321 - render the report screenshots from real files (nothing is typed by hand).

usage: make_shots.py --rootfs <extracted TR321-B rootfs> --evidence <report_dir>/emulation_evidence --image <report_dir>/image
  1.png          lib/upgrade/platform.sh (vendor file)
  2.png          usr/sbin/verify_image main() listing (emulation_evidence/static/verify_image_main.asm)
  3.png          usr/lib/lua/luci/controller/admin/administrate.lua:391-398 (vendor file)
  4_emulation.png  guest transcript of the full-system run (emulation_evidence/poc_fullsystem/final/*)
  5_emulation.png  HTTP responses of the full-system run + result of the injected command
"""
import argparse
import html
import json
import re
import shlex
import textwrap
from pathlib import Path

SHOT = Path.home() / 'FirmwareUpdateAudit/tools/shot/shot.py'


def text_of(body):
    """visible text of a captured HTML response (scripts/styles/tags removed, whitespace collapsed)"""
    t = re.sub(rb'<script.*?</script>', b'', body, flags=re.S)
    t = re.sub(rb'<style.*?</style>', b'', t, flags=re.S)
    t = html.unescape(re.sub(rb'<[^>]+>', b' ', t).decode('latin1'))
    return re.sub(r'\s+', ' ', t).strip()


def response(evidence, name):
    raw = (evidence / ('%s.body' % name)).read_bytes()
    if raw.startswith(b'HTTP/1.1 100 Continue'):          # curl shows the interim reply first
        raw = raw.split(b'\r\n\r\n', 1)[1]
    head, _, body = raw.partition(b'\r\n\r\n')
    return head.split(b'\r\n')[0].decode('latin1'), text_of(body)


def excerpt(path, first, last, strip_cr=True):
    """real lines of a file from the line containing `first` up to the line containing `last`"""
    lines = [l.rstrip('\r\n') if strip_cr else l.rstrip('\n') for l in Path(path).read_text(errors='replace').splitlines(True)]
    a = next(i for i, l in enumerate(lines) if first in l)
    b = next(i for i, l in enumerate(lines) if last in l and i >= a)
    return lines[a:b + 1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--rootfs', required=True)
    ap.add_argument('--evidence', required=True)
    ap.add_argument('--image', required=True)
    a = ap.parse_args()
    root, ev, img = Path(a.rootfs), Path(a.evidence), Path(a.image)
    img.mkdir(parents=True, exist_ok=True)
    run = ev / 'poc_fullsystem/final'
    specs = []

    def shot(name, lang, start, hl, title, code):
        out = img / name
        spec = {'output': str(out.resolve()), 'lang': lang, 'start_line': start, 'hl_lines': hl, 'title': title, 'code': code}
        sp = img / ('_%s.json' % name)
        sp.write_text(json.dumps(spec, indent=1) + '\n')
        specs.append(sp)

    # ---------------------------------------------------------------- 1: platform.sh
    plat = [l.rstrip('\r\n') for l in (root / 'lib/upgrade/platform.sh').read_text().splitlines(True)]
    shot('1.png', 'bash', 1, [[3, 12], [14, 19]],
         'TR321-B (Bivocom321-B1-21.1.0.22.img) rootfs: lib/upgrade/platform.sh:3-19 - the only image check before "mtd write"',
         '\n'.join(plat) + '\n')

    # ---------------------------------------------------------------- 2: verify_image main()
    asm = [re.sub(r' {2,}', '  ', l.rstrip('\r\n')).rstrip() for l in (ev / 'static/verify_image_main.asm').read_text().splitlines()]
    lo, hi = 13, 53                                        # listing lines 14-54 = 0x4006a4 .. 0x400754
    shot('2.png', 'text', lo + 1, [[16, 17], [28, 29], [47, 49], 52],
         'usr/sbin/verify_image main @0x400670 (MIPS32 LE, stripped): open(argv[1]) -> read(fd, buf, 0x40) -> strstr(name, argv[2]); listing lines 14-54 = 0x4006a4-0x400754',
         '\n'.join(asm[lo:hi + 1]) + '\n')

    # ---------------------------------------------------------------- 3: LuCI FTP upgrade
    lua = [l.replace('\t', '  ').rstrip('\r\n') for l in (root / 'usr/lib/lua/luci/controller/admin/administrate.lua').read_text().splitlines(True)]
    shot('3.png', 'lua', 391, [[392, 393], 396],
         'usr/lib/lua/luci/controller/admin/administrate.lua:391-398 - FTP upgrade: four form values concatenated into a shell command (tabs shown as 2 spaces)',
         '\n'.join(lua[390:398]) + '\n')

    # ---------------------------------------------------------------- 4: guest transcript
    tty = [l.rstrip('\r\n') for l in (run / 'transcript_ttyS1.log').read_text(errors='replace').splitlines()]
    con = [l.rstrip('\r\n') for l in (run / 'console_ttyS0.log').read_text(errors='replace').splitlines()]
    out = ['# guest transcript, emulation_evidence/poc_fullsystem/final/transcript_ttyS1.log (lab script on the serial console)']
    out += excerpt(run / 'transcript_ttyS1.log', '@@BOOTED', '@@NET_READY')
    out += ['# [1] CLI path: vendor /sbin/sysupgrade --test on four images (vendor init running, PID 1 = procd)']
    out += excerpt(run / 'transcript_ttyS1.log', '$ sysupgrade -T /tmp/vendor.img', '@@CLI_END')[:-1]
    out += ['# [2] web path, step 2: the vendor chain calls the flash tool (sbin/mtd is a logging shim in the ram disk)']
    out += excerpt(run / 'transcript_ttyS1.log', '@@FIRMWARE_IMG', '@@MTD_SHIM vendor mtd')
    tail = [l for l in con if 'reboot: Restarting system' in l]
    if tail:
        out += ['# console_ttyS0.log (kernel):'] + tail
    out = [l.replace('\t', '  ') for l in out]
    hl = []
    for i, l in enumerate(out):
        for name, code in (('tampered', '[exit=0]'), ('truncated', '[exit=0]'), ('renamed', '[exit=1]')):
            if l == code and any('$ sysupgrade -T /tmp/%s.img' % name == x for x in out[max(0, i - 3):i]):
                hl.append(i + 1)
        if (l.startswith('@@MTD_SHIM ') and 'argv' in l) or 'vendor mtd (' in l or 'Check CRC Failed' in l or 'reboot: Restarting' in l:
            hl.append(i + 1)
    shot('4_emulation.png', 'text', 1, hl,
         'Full-system QEMU (qemu-system-mipsel, Malta): vendor sysupgrade/verify_image/firmware_verify on the test images, then the web-triggered flash call',
         '\n'.join(out) + '\n')

    # ---------------------------------------------------------------- 5: HTTP responses + injection result
    meta = json.loads((run / 'run.json').read_text())
    out = ['# host side: real HTTP responses captured from the emulated TR321-B (emulation_evidence/poc_fullsystem/final/*.body),',
           '# visible page text from the anchor shown, whitespace collapsed']
    inj = next(r for r in meta['http'] if r['step'] == '07_ftp_inject')
    injected = next(x[len('ftp_ip='):] for x in shlex.split(inj['cmd']) if x.startswith('ftp_ip='))
    table = [  # (capture, what the client sent, anchor in the visible page text, end marker or None, max characters)
        ('00_unauth_get', 'GET router_upgrade, no session', 'Authorization Required', None, 90),
        ('00_unauth_upload', 'POST router_upgrade + tampered.img, no session', 'Bad Gateway', None, 60),
        ('04_upload_renamed_control', 'POST router_upgrade + renamed.img (name field in the 64-byte header changed)', 'The uploaded image file', None, 200),
        ('05_upload_tampered', 'POST router_upgrade + tampered.img (2 payload bytes flipped, header untouched)', 'The flash image was uploaded', ' Note:', 320),
        ('06_upload_truncated', 'POST router_upgrade + truncated.img (first 1 MiB of the 9.5 MiB image)', 'The flash image was uploaded', ' Note:', 320),
        ('09_step2_flash', 'POST router_upgrade step=2 (tampered.img uploaded again before)', 'The system is flashing now', '. ', 200),
    ]
    hl = []
    for name, what, anchor, end, limit in table:
        status, text = response(run, name)
        out.append('[%s]  %s' % (name, what))
        out.append('    HTTP -> %s' % status)
        i = text.find(anchor)
        seg = text[i:i + limit].strip() if i >= 0 else text[:limit].strip()
        if end:
            j = seg.find(end, 1)
            if j > 0:
                seg = seg[:j + (0 if end == ' Note:' else len(end))].strip()   # sentence end kept, trailing note dropped
        for n, piece in enumerate(textwrap.wrap(seg, 106)):
            out.append('    ' + ('' if n == 0 else '... ') + piece)
            if (name in ('05_upload_tampered', '00_unauth_get') and n == 0) or '9f1db829f6ae2095722651e5c9fc5c69 Size' in piece:
                hl.append(len(out))
    status, _ = response(run, '07_ftp_inject')
    out.append('[07_ftp_inject]  POST ftp_upgrade, form field ftp_ip (URL-decoded):')
    for n, piece in enumerate(textwrap.wrap(injected, 104)):
        out.append('    ' + ('' if n == 0 else '  ') + piece)
    out.append('    HTTP -> %s' % status)
    out += ['# guest, right after that request (transcript_ttyS1.log):']
    base = len(out)
    out += excerpt(run / 'transcript_ttyS1.log', '@@PWNED -', '@@PWNED_CONTENT_END')
    for k in (0, 2):
        hl.append(base + 1 + k)
    out += ['# md5 of the tampered image on the host: %s (sha256 %s...)' % (meta['tampered_img_md5'], meta['images_sha256']['tampered'][:16])]
    shot('5_emulation.png', 'text', 1, hl,
         'Full-system QEMU: LuCI firmware upgrade over HTTP (admin session unless stated) and the FTP-upgrade command injection',
         '\n'.join(out) + '\n')
    print('\n'.join(str(s) for s in specs))


if __name__ == '__main__':
    main()
