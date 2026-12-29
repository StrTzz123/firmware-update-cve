#!/usr/bin/env python3
"""render image/4_emulation.png and image/5_emulation.png from the archived raw evidence (verbatim lines)"""
import json, subprocess, sys
from pathlib import Path
RD = Path("/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/QNAP/QGenie-103N__B08-22")
EV = RD / "emulation_evidence"
SHOT = "/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py"
run = EV / "l1-unauth-upgrade-20261228T2234"
console = [l.rstrip("\r") for l in (run / "console.log").read_text(errors="replace").split("\n")]
res = json.loads((run / "result.json").read_text())
vm = (run / "qemu_cmd.txt").read_text().strip()


def grep(*keys):
    return [l for l in console if any(k in l for k in keys)]


def shot(n, title, lines, hl):
    out = RD / "image" / ("%d_emulation.png" % n)
    spec = {"output": str(out), "lang": "text", "start_line": 1, "hl_lines": [i for i, l in enumerate(lines, 1) if any(k in l for k in hl)], "title": title, "code": "\n".join(lines) + "\n"}
    sp = RD / "emulation_evidence" / ("shot%d.json" % n)
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, SHOT, str(sp)], capture_output=True, text=True)
    print(n, r.returncode, r.stdout[-120:], r.stderr[-300:])


p1, p2 = res["probes"][0], res["probes"][1]
L = ["; full-system QEMU: qemu-system-mipsel -M malta -cpu 24Kf -m 256, Debian kernel 4.19.0-21-4kc-malta, vendor rootfs as initramfs (run 2026-12-28 22:34)"]
L += ["; host side - poc/emu/run_l1.py, plain sockets, NO Cookie header, NO credentials (result.json)"]
L += ["  GET  %-11s -> %s | %d bytes | title %r | login form: %s" % (p1["target"], p1["status"], p1["response_bytes"], p1["title"], p1["has_login_form"])]
L += ["  POST %-11s -> %s | %d request bytes: multipart field \"binfile\" = forged update file attack_s.bin" % (p2["target"], "no HTTP response (httpd closed the connection after calling reboot())" if not p2["status"] else p2["status"], p2["body_bytes"])]
L += ["; guest serial console (verbatim)"]
L += grep("http_rule with the factory defaults")
L += grep("http_rule after the admin password change")
L += grep("httpd started (command line")
L += grep("waitfor timeout 30 secs")
L += [l for l in grep("[mtdshim pid %s]" % grep("httpd started (command line")[0].split("pid(s) ")[1].split(",")[0]) if "reboot(19088743)" in l][:1]
L += grep("s after 100s: /tmp/fw_correct")
L += grep("files left by the chain in /tmp")
shot(4, "Emulation (full-system QEMU): unauthenticated GET /log.cgi vs. POST /upgrade.cgi after the admin password was changed", L,
     ["POST /upgrade.cgi", "factory defaults", "after the admin password", "waitfor", "reboot(19088743)", "ezp_firmware_"])

l2 = [l.rstrip() for l in (EV / "l2-qemu-user/l2_ezpup_output.txt").read_text().split("\n")]
M = ["; A. same VM: the vendor updater chain run on the forged file (upgraded <file> -> ezpup -> mtd), serial console (verbatim)"]
M += grep("upgraded exit code")
M += grep("stop dnsmasq with pid")
M += grep("Could not open mtd device: linux")
M += grep("after 100s+manual run")
M += [""]
M += ["; B. Level 2, qemu-user 10.2.1: unmodified vendor ezpup + unmodified vendor mtd on the forged files (poc/emu/l2_ezpup.sh)"]
on = False
for l in l2:
    if l.startswith("== attack_s.bin") or l.startswith("== tampered.bin"):
        on = True
    elif l.startswith("== ") or l.strip() == "":
        on = False
    if on and "mtd.verify" not in l:
        M.append(l)
shot(5, "Emulation: L1 VM mtd verify=verify:ok (stops at missing linux MTD); L2 qemu-user ezpup decrypts & rejects tampered CRC (write lacks /dev/nvram)", M,
     ["mtd.verify=", "stream 1", "Incorrect image data checksum", "Image file verify fail", "not reached", "Could not open mtd"])
print("\n".join(L)); print("-----"); print("\n".join(M))
