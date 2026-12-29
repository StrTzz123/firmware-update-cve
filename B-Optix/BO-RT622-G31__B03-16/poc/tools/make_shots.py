#!/usr/bin/env python3
"""Render the B03-16 report screenshots from real files with tools/shot/shot.py.

usage: python3 -I make_shots.py <rootfs_dir> <work_dir> <run_dir> <report_dir> <which: static|emu|all>
Every snippet is taken verbatim from the extracted firmware / captured logs.
"""
import json
import subprocess
import sys
from pathlib import Path

rootfs, work, run, report = [Path(p) for p in sys.argv[1:5]]
which = sys.argv[5] if len(sys.argv) > 5 else "all"
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
img = report / "image"
img.mkdir(parents=True, exist_ok=True)


def lines_of(path, a, b):
    """1-based inclusive line range of a text file, verbatim."""
    src = path.read_text(encoding="utf-8", errors="replace").split("\n")
    return "\n".join(src[a - 1:b]) + "\n"


def render(name, lang, start, hl, title, code):
    spec = {"output": str(img / name), "lang": lang, "start_line": start, "hl_lines": hl, "title": title, "code": code}
    sp = work / "shots"
    sp.mkdir(exist_ok=True)
    sj = sp / (name + ".json")
    sj.write_text(json.dumps(spec, ensure_ascii=False))
    r = subprocess.run([sys.executable, str(SHOT), str(sj)], capture_output=True, text=True)
    print(name, "rc=%d" % r.returncode, (r.stderr or r.stdout).strip()[-300:])
    assert r.returncode == 0 and (img / name).exists()


if which in ("static", "all"):
    # 1: the only platform image check for this board: a ubus call into fwupdated (CRC/metadata, no signature)
    render("1.png", "bash", 28, [[35, 35], [41, 42], [44, 53]],
           "/lib/upgrade/platform.sh:28-54  (bo-rt622-g31) platform_check_image = `ubus call fwupdate test` -- no signature step",
           lines_of(rootfs / "lib/upgrade/platform.sh", 28, 54))
    # 2: sysupgrade check chain and -F
    render("2.png", "bash", 196, [[206, 208]],
           "/sbin/sysupgrade:196-214  image check loop -- --force turns any failed check into a warning (OTA path always passes -F)",
           lines_of(rootfs / "sbin/sysupgrade", 196, 214))
    # 3: fwupdated OTA launch site (capstone listing of the vendor binary)
    dis = (work / "logs" / "disasm_fwupdated_1.txt").read_text().split("\n")
    seg = []
    on = False
    for l in dis:
        if l.startswith("0x0040329c"):
            on = True
        if on:
            seg.append(l.rstrip())
        if l.startswith("0x004032cc"):
            break
    text = "\n".join(seg) + "\n"
    (work / "shots_fwupdated_ota_site.txt").write_text(text)
    lines = text.split("\n")
    hl = [i + 1 for i, l in enumerate(lines) if l.startswith(("0x004032a4", "0x004032a8", "0x004032ac", "0x004032b0", "0x004032b4"))]
    render("3.png", "text", 1, hl,
           "/sbin/fwupdated (aarch64) 0x40329c-0x4032cc: OTA end of state machine -- `system(\"sleep 2; sysupgrade -F /tmp/fwupdate.bin ...\")` when error_code==0",
           text)

if which in ("emu", "all"):
    guest = (run / "guest.log").read_text(encoding="utf-8", errors="replace").replace("\r", "")
    cmd1 = guest[guest.index("=== B03-16 emulation PoC"):]
    cmd1 = cmd1[:cmd1.index("--- [E]")]
    import re
    guest = re.sub(r"\x1b\[[0-9;]*m", "", guest)
    cmd2 = guest[guest.index("### lab cmd 2") + len("### lab cmd 2  [uptime 167.34]"):]
    cmd2 = cmd2[:cmd2.index("### lab cmd 2 exit")] if "### lab cmd 2 exit" in cmd2 else cmd2
    l4src = [l.rstrip() for l in cmd1.split("\n") if l.strip()]
    l4src[0] = l4src[0][:118] + " ...(etc/openwrt_release, truncated) ==="
    t4 = "\n".join(l4src) + "\n"
    (work / "shot_emu_checks.txt").write_text(t4)
    hl4 = [i + 1 for i, l in enumerate(t4.split("\n"))
           if '"check_code"' in l or l.startswith("sysupgrade -") or "will update anyway" in l]
    render("4_emulation.png", "text", 1, hl4,
           "Full-system QEMU, vendor rootfs + /sbin/fwupdated: ubus fwupdate test / sysupgrade -T on the vendor image, a forged image, random data and a stripped image (guest console log)",
           t4)
    srv = [l for l in (run / "http_server.log").read_text().split("\n") if "port=80 " in l and l.strip()]
    con = (run / "console.log").read_text(encoding="utf-8", errors="replace").replace("\r", "").split("\n")
    keep = ("Sending TERM", "Sending KILL", "cannot create kernel volume", "ubiupdatevol: error", "tar: write error", "sysupgrade successful", "reboot: Restarting")
    tail = [l for l in con if any(k in l for k in keep)]
    parts = ["[1] on-path server (plain HTTP, private netns) -- request log, all requests have Host: update.snr.systems"] + srv
    parts += ["", "[2] guest console (same boot): OTA check, ubus fwupdate update, process list while sysupgrade runs"] + cmd2.strip("\n").split("\n")
    parts += ["", "[3] QEMU serial console, NAND flash stage run on the OTA payload (no UBI device exists in the emulator)"] + tail
    t5 = "\n".join(parts) + "\n"
    (work / "shot_emu_ota.txt").write_text(t5)
    hl5 = [i + 1 for i, l in enumerate(t5.split("\n"))
           if "port=80 GET" in l or "process:" in l or "fwupdate.bin" in l and "md5" not in l or "/tmp/fwupdate.bin" in l or "reboot: Restarting" in l or "ubiupdatevol: error" in l]
    render("5_emulation.png", "text", 1, hl5,
           "OTA over plain HTTP: requests sent by the emulated device, vendor OTA client result, and the flash stage it triggers on the attacker image",
           t5)
print("done")
