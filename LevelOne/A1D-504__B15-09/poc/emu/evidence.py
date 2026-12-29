#!/usr/bin/env python3
"""Compose the emulation-evidence excerpts from the raw run logs (verbatim lines; dropped lines are
replaced by an explicit "[... N vendor log line(s) omitted ...]" marker).

usage: evidence.py <run_dir> <out_dir>
  <out>/poc1_online_upgrade.txt   stand-in server log + guest console of PoC 1
  <out>/poc2_http_upload.txt       curl request/response + guest console of PoC 2
"""
import re, sys
from pathlib import Path

run, out = Path(sys.argv[1]), Path(sys.argv[2])
out.mkdir(parents=True, exist_ok=True)
ansi = re.compile(r'\x1b\[[0-9;]*m')


def console():
    return [ansi.sub('', l.rstrip('\r')) for l in (run / 'console.log').read_text(errors='replace').split('\n')]


def pick(lines, first, last, keep):
    """lines from the first match of `first` up to and including `last`; only `keep` lines survive"""
    i = next(n for n, l in enumerate(lines) if re.search(first, l))
    res, skipped = [], 0
    for l in lines[i:]:
        if re.search(keep, l):
            if skipped:
                res.append('[... %d vendor log line(s) omitted ...]' % skipped)
                skipped = 0
            res.append(l)
        else:
            skipped += 1
        if re.search(last, l):
            break
    return res


c = console()
srv = [l.rstrip('\r') for l in (run / 'http_server.log').read_text(errors='replace').split('\n') if 'stand-in server:' in l]

poc1 = ['# poc/emu/logs/http_server.log  (host stand-in HTTP server = the on-path attacker; reached by the guest as download.acti.com)']
poc1 += srv[:4]
poc1 += ['# poc/emu/logs/console.log  (guest serial console; PoC 1 runs the two commands aistreamer issues for the browser\'s',
         '# CHECK_NEW_FIRMWARE and FIRMWARE_NETWORK requests: "/etc/init.d/auto_check_new_fw %s %d" and "/etc/init.d/fw_auto_upgrade ENCODER")']
poc1 += pick(c, r'^\[poc\] vendor index URL', r'^### END-STATE-1',
             r'^\[poc\]|^Connecting to|100%|PAYLOAD|^\[STUB|^Erase mtd|^Write firmware|^### |MARKER')
(out / 'poc1_online_upgrade.txt').write_text('\n'.join(poc1) + '\n')

probes = (run / 'http_probes.txt').read_text(errors='replace')
m = re.search(r'\$ (curl [^\n]*cgi-bin/cmd/update\?FIRMWARE_SAVE[^\n]*)\n(HTTP/1\.1 \d+[^\n]*\n(?:[^\n]+\n)*?\n(?:OK|ERROR[^\n]*)\n)', probes)
curl_cmd = re.sub(r'@\S+/upload_body\.bin', '@upload_body.bin', m.group(1))      # only the host path of the body file is shortened
poc2 = ['# poc/emu/logs/http_probes.txt  (host -> emulated camera, no credentials of any kind; only the host path of the',
        '# body file after --data-binary is shortened here):',
        '$ ' + curl_cmd, m.group(2).rstrip('\n')]
poc2 += ['# poc/emu/logs/console.log  (guest serial console; what the vendor web daemon did with the unauthenticated upload)']
poc2 += pick(c, r'^HttpFormParser: file:', r'MARKER /var/run/PWNED_HTTP_UPLOAD',
             r'^HttpFormParser|HandleFwSaveCmd|RebootStage|^Erase mtd|^\[STUB|^Write firmware|fw_upg_patch|PAYLOAD|watchdog start|'
             r'SAVE_REBOOT|^### |^\[state\] (uid|firmware|MARKER)')
(out / 'poc2_http_upload.txt').write_text('\n'.join(poc2) + '\n')
for f in ('poc1_online_upgrade.txt', 'poc2_http_upload.txt'):
    print('==', f)
    for n, l in enumerate((out / f).read_text().split('\n'), 1):
        print('%3d %s' % (n, l[:170]))
