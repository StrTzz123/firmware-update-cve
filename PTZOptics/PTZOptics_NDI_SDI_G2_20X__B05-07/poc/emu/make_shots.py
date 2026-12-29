#!/usr/bin/env python3
"""Render the report screenshots (image/*.png) with tools/shot/shot.py.

Sources (all real evidence kept in the report):
  poc/disasm/1_init_tcpsocket.txt, 2_unpack_download.txt, 3_md5_verify_flasher.txt  (capstone lines of /home/upgrade)
  poc/emu/evidence_final/transcript.txt, daemon_chain.txt                              (captured emulation output)

usage: make_shots.py   (writes image/1.png .. image/5_emulation.png next to poc/)
"""
import json
import subprocess
import sys
from pathlib import Path

POC = Path(__file__).resolve().parent.parent          # <report_dir>/poc
RD = POC.parent                                       # <report_dir>
IMG = RD / "image"
SHOT = RD.parents[2] / "tools/shot/shot.py"           # ~/FirmwareUpdateAudit/tools/shot/shot.py
PY = str(Path.home() / ".conda/envs/iotverify/bin/python")


def lines_of(path):
    return Path(path).read_text().splitlines()


def find(lines, *needles, nth=0):
    """Absolute (1-based) line numbers [list] of the lines that contain all `needles`
    (only the n-th match when `nth` is given)."""
    hits = [i + 1 for i, l in enumerate(lines) if all(n in l for n in needles)]
    if len(hits) <= (nth or 0):
        sys.exit("no line %d contains %r in the source" % (nth, needles))
    return [hits[nth]] if nth is not None else hits


d1 = POC / "disasm/1_init_tcpsocket.txt"
d2 = POC / "disasm/2_unpack_download.txt"
d3 = POC / "disasm/3_md5_verify_flasher.txt"
tr = POC / "emu/evidence_final/transcript.txt"
dc = POC / "emu/evidence_final/daemon_chain.txt"
l1, l2, l3, lt, ld = (lines_of(x) for x in (d1, d2, d3, tr, dc))

SPECS = [
    {"output": str(IMG / "1.png"), "lang": "text", "code_file": str(d1),
     "title": "home/upgrade (PTZOptics V6.3.29, ARM, stripped): init_tcpsocket() @ 0x9be8 - bind 0.0.0.0:5555 / listen",
     "hl_lines": find(l1, "0x15b3") + find(l1, "INADDR_ANY") + find(l1, "bind(fd") + find(l1, "listen(fd")},
    {"output": str(IMG / "2.png"), "lang": "text", "code_file": str(d2),
     "title": "home/upgrade: accept() -> recv(0x910) -> unpack() switch -> 'D' handler 0x10fd0 (no login, path verbatim)",
     "hl_lines": find(l2, "bl  #0x9730") + find(l2, "busy = 1") + find(l2, "recv(connfd") + find(l2, "switch (cmd)")
                + find(l2, "EMPTY buffer") + find(l2, '"expected" digest') + find(l2, 'fopen(dst, "wb")') + find(l2, "md5_verify(dst")},
    {"output": str(IMG / "3.png"), "lang": "text", "code_file": str(d3),
     "title": "home/upgrade: md5_verify() @ 0xc198 (client-supplied digest is the only check) and the flasher trigger @ 0x14a48",
     "hl_lines": find(l3, "/usr/bin/md5sum") + find(l3, "strcat(cmd, file)") + find(l3, "popen(cmd") + find(l3, "memcmp(md5sum(file)")
                + find(l3, "access(\"/dev/mtd_upgrade\")") + find(l3, "/bin/ls /dev/ | grep .img")},
    {"output": str(IMG / "4_emulation.png"), "lang": "text", "code_file": str(tr),
     "title": "QEMU full-system emulation: poc_5555.py against guest TCP 5555 (no credentials) + guest console evidence",
     "hl_lines": find(lt, "guest netstat: tcp 0 0 0.0.0.0:5555") + find(lt, "step1 [*] TCP connect")
                + find(lt, "step1 [<] reply #2")
                + find(lt, "-rw-r--r-- 1 root root 232 Dec 28 21:06 /home/poc_cwd.txt")
                + find(lt, "17a75d1bbef333a8090659e6a7491bd7 /home/poc_cwd.txt")
                + find(lt, "Dec 28 21:06 /etc/poc_b05_07_absolute", nth=0)
                + find(lt, "17a75d1bbef333a8090659e6a7491bd7 /etc/poc_b05_07_absolute")
                + find(lt, "step4 [<] reply #2") + find(lt, "uid=0(root)", nth=1)
                + find(lt, "Dec 28 21:07 /dev/poc_plain.img")
                + find(lt, "17a75d1bbef333a8090659e6a7491bd7 /dev/poc_plain.img")
                + find(lt, "-rw-r--r-- 1 root root 0 Dec 28 21:07 /dev/onvif_upgrade_flag")
                + find(lt, "guest rebooted after arming")},
    {"output": str(IMG / "5_emulation.png"), "lang": "text", "code_file": str(dc),
     "title": "Vendor /home/upgrade debug output on the emulated camera's serial console: md5 ok -> armed -> flasher thread -> reboot",
     "hl_lines": find(ld, "unpack[2504] md5 verify succeed") + find(ld, "filename_path: ../dev/onvif_upgrade_flag")
                + find(ld, "current mode: mtd_upgrade_func") + find(ld, "upgrade_filename: /dev/poc_plain.img")
                + find(ld, "ALL_MTD upgrade succeed") + find(ld, "MTD upgrade finish, reboot") + find(ld, "reboot: Restarting system")},
]

IMG.mkdir(exist_ok=True)
for spec in SPECS:
    tmp = Path(spec["output"]).with_suffix(".spec.json")
    tmp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([PY, str(SHOT), str(tmp)], capture_output=True, text=True)
    print(Path(spec["output"]).name, "rc=%d" % r.returncode, (r.stderr or r.stdout).strip()[-200:])
    tmp.unlink()
    html = Path(spec["output"]).with_suffix(".html")   # shot.py leaves <name>.html next to the png
    if html.exists():
        html.unlink()
print("done")
