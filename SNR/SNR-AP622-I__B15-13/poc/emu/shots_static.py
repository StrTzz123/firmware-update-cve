#!/usr/bin/env python3
"""Render the static-code screenshots from the real extracted firmware files.
Usage: shots_static.py <_work> <report_dir>"""
import json, pathlib, subprocess, sys
W = pathlib.Path(sys.argv[1]); RD = pathlib.Path(sys.argv[2])
ROOT = W / 'rootfs'
SHOT = '/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py'
def lines(rel, a, b):
    src = (ROOT / rel).read_text(encoding='utf8', errors='replace').split('\n')
    return '\n'.join(src[a - 1:b]) + '\n'
specs = [
    dict(output=str(RD / 'image/1.png'), lang='bash', start_line=202, hl_lines=[[202, 214]],
         title='sbin/sysupgrade:202-214 — the only image checks (hook list line 138: sysupgrade_image_check="platform_check_image fwtool_check_image"); --force skips them',
         code=lines('sbin/sysupgrade', 202, 214)),
    dict(output=str(RD / 'image/2.png'), lang='bash', start_line=31, hl_lines=[[58, 61]],
         title='lib/upgrade/platform.sh:31-68 — platform_check_image() is a no-op for snr-ap622-i ("do nothing, check image in fwtool_check_image")',
         code=lines('lib/upgrade/platform.sh', 31, 68)),
    dict(output=str(RD / 'image/3.png'), lang='lua', start_line=19, hl_lines=[[21, 24]],
         title='usr/lib/lua/nws/wlc/firmware.lua:19-26 — download(): curl -k (TLS certificate verification disabled) for CLI/ubus URL upgrades',
         code=lines('usr/lib/lua/nws/wlc/firmware.lua', 19, 26)),
]
for s in specs:
    sp = W / ('shots/' + pathlib.Path(s['output']).stem + '.json')
    sp.parent.mkdir(exist_ok=True)
    sp.write_text(json.dumps(s, indent=1))
    r = subprocess.run(['python3', SHOT, str(sp)], capture_output=True, text=True)
    print(pathlib.Path(s['output']).name, r.returncode, (r.stdout + r.stderr).strip()[-200:])
