#!/usr/bin/env python3
"""Render the static-code screenshots of the report from the real vendor files.

usage: python3 make_shots.py <report_dir> <extracted_rootfs_dir>
The three spec files are written to <report_dir>/poc/shots/ (they embed the exact excerpt,
so each PNG can be re-rendered and compared without unpacking the firmware again).
"""
import json
import os
import subprocess
import sys

rd, rootfs = sys.argv[1], sys.argv[2]
SHOTS = [
    ("1.json", "www/pages/cgi-bin/upload.py", "python", 47, 80, [49, 50, [52, 79]],
     "/www/pages/cgi-bin/upload.py:47-80  (FW 0153 rootfs image image-lspeed-quark.ext3) - "
     "upload stored verbatim, only zip member names / declared sizes checked"),
    ("2.json", "etc/custscripts/firmup_mon.sh", "bash", 1, 49, [[10, 10], [40, 44]],
     "/etc/custscripts/firmup_mon.sh:1-49  (root daemon, upgradefw.service) - any "
     "/var/volatile/lte57xfw.zip triggers writefw.sh, no verification call"),
    ("3.json", "etc/custscripts/writefw.sh", "bash", 61, 105, [[79, 79], [82, 93], [105, 105]],
     "/etc/custscripts/writefw.sh:61-105 - unzip (CRC only), overwrite the boot files of both slots (cp result unchecked), reboot"),
]
os.makedirs(os.path.join(rd, "poc", "shots"), exist_ok=True)
os.makedirs(os.path.join(rd, "image"), exist_ok=True)
for spec_name, rel, lang, first, last, hl, title in SHOTS:
    lines = open(os.path.join(rootfs, rel), encoding="utf-8", errors="replace").read().split("\n")
    code = "\n".join(lines[first - 1:last]) + "\n"
    out = os.path.join(rd, "image", spec_name.replace(".json", ".png"))
    spec = {"output": out, "lang": lang, "start_line": first, "hl_lines": hl, "title": title, "code": code}
    sp = os.path.join(rd, "poc", "shots", spec_name)
    json.dump(spec, open(sp, "w"), indent=1)
    p = subprocess.run([sys.executable, os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py"), sp],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print("%-22s rc=%d %s %d lines" % (spec_name, p.returncode, (p.stdout.strip().splitlines() or [""])[-1][:80], last - first + 1))
