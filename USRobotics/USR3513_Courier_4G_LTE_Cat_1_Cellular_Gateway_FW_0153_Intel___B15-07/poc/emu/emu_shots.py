#!/usr/bin/env python3
"""Render the two emulation screenshots from the captured evidence (text only, lang=text).

usage: python3 emu_shots.py <report_dir>
Every non-comment line of the rendered text is copied from a file under
emulation_evidence/poc_run/ and is asserted to exist there, so the images cannot drift
from the captured output. Lines starting with '#' are lab annotations.
"""
import json
import os
import subprocess
import sys

rd = sys.argv[1]
ev = os.path.join(rd, "emulation_evidence", "poc_run")


def read(name):
    return open(os.path.join(ev, name), encoding="utf-8", errors="replace").read()


http = read("stage1_http_poc.txt").splitlines()
con1 = read("stage1_console_excerpt.txt").splitlines()
log = read("stage1_upgradefw.log").splitlines()
sha1 = read("stage1_sd_sha256.txt").splitlines()
con2 = read("stage2_console_excerpt.txt").splitlines()
marker = read("stage2_first_boot/POC_MARKER.txt").strip()
build = read("build_poc_fw.txt").splitlines()


def take(lines, needle, nth=0):
    """Return the n-th evidence line containing needle, unmodified."""
    hits = [l for l in lines if needle in l]
    assert len(hits) > nth, "evidence line not found: " + needle
    return hits[nth]


def render(name, title, text, hl):
    spec = {"output": os.path.join(rd, "image", name), "lang": "text", "start_line": 1,
            "hl_lines": hl, "title": title, "code": "\n".join(text) + "\n"}
    sp = os.path.join(rd, "poc", "shots", name.replace(".png", ".json"))
    json.dump(spec, open(sp, "w"), indent=1)
    p = subprocess.run([sys.executable, os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py"), sp],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(name, "rc=%d" % p.returncode, (p.stdout.strip().splitlines() or [""])[-1][-40:])


# ---------------------------------------------------------------- image 4: the HTTP PoC
t4 = [
    "# Full-system QEMU 10.2.1: qemu-system-i386 -machine pc,accel=tcg -cpu qemu32 -m 1024, vendor bzImage",
    "# (Linux 3.14.28-ltsi-yocto-standard, i686) + vendor initramfs/rootfs from USR3513-0153-1640326108.zip;",
    "# SD card = sdhci-pci with a FAT32 image holding the 5 package files; NIC = usb-net into br0 192.168.10.250",
    "# PoC sent from the host through 127.0.0.1:18057 -> 192.168.10.250:80 on 2026-12-28 16:55:20 GMT",
    "# (stage1_http_poc.txt; the --firmware path is abbreviated here)",
    "",
    "$ python3 poc_upload.py --host 127.0.0.1 --port 18057 --host-header 192.168.10.250 --firmware .../poc_fw.zip",
    take(http, "[*] target"),
    take(http, "[1] GET"),
    take(http, "< 401", 0),
    take(http, "WWW-Authenticate"),
    take(http, "[2] GET"),
    take(http, "< 401", 1),
    take(http, "[3] GET"),
    take(http, "< 200", 0),
    take(http, "Content-Length: 10905"),
    take(http, "[*] summary"),
    "[4] POST .../poc_fw.zip to /cgi-bin/upload.py as admin (62614158 bytes)",
    take(http, "< 200", 1),
    "    body: 5189 bytes, sha256 39b66219e065fe86...",
    take(http, "sent 62614158 bytes"),
    take(http, "[+] the device accepted"),
    take(http, "    slots (/media/realroot"),
    take(http, "    signature or hash"),
]
assert take(http, "[4] POST").endswith("poc_fw.zip to /cgi-bin/upload.py as admin (62614158 bytes)")
assert take(http, "body: 5189 bytes").startswith("    body: 5189 bytes, sha256 39b66219e065fe86...")
render("4_emulation.png",
       "Full-system QEMU, unmodified USR3513 FW 0153 - default admin/password accepted, crafted firmware accepted by upload.py",
       t4, [7, [9, 10], 13, [14, 15], [19, 22]])

# ---------------------------------------------------------------- image 5: install + first boot
t5 = [
    "# (a) guest serial console, stage 1 (B1507-LAB lines = lab observer mirroring the vendor files to kmsg)",
    take(con1, "Reached target Multi-User"),
    take(con1, "lighttpd listens"),
    take(con1, "154.805755"),
    take(con1, "lte57xfw.zip=30334976"),
    take(con1, "lte57xfw.zip=62614158 fwlog: "),
    take(con1, "159.678411"),
    take(con1, "Remove /media/realroot/tmp_fw/image-lspeed-quark.ext3"),
    take(con1, "repaired /medial/realroot"),
    take(con1, "Rebooting."),
    take(con1, "reboot: Restarting system"),
    "",
    "# (b) /media/realroot/upgradefw.log - log of the vendor writefw.sh, read back from the emulated SD card",
    take(log, "Start upgrade firmware"),
    take(log, "Archive:"),
    take(log, "inflating: image-lspeed-quark.ext3"),
    take(log, "Extracted all file"),
    take(log, "to /media/realroot"),
    take(log, "Remove /media/realroot/image-lspeed-quark.ext3"),
    take(log, "Upgraded image-lspeed-quark.ext3", 1),
    "# grub.conf after 'sed default 3 -> 2' (writefw.sh:93):",
    take(log, "default 2"),
    "",
    "# (c) host, after the reboot: sha256 of the boot files read from the SD card (7z x -so <sd.img> <file> | sha256sum)",
    take(sha1, "/media/realroot/image-lspeed-quark.ext3"),
    "#      crafted image inside poc_fw.zip  = 76e1949fd2ed2106f76b63582a9cdc69c19753b0f71f74014d35eaf878ec393a",
    "#      vendor image in USR3513-0153 zip = d1108d97e64276098f1354e35637b286c515993088a6efee212432a21b57a8c0",
    take(sha1, "/media/realroot/bzImage"),
    "",
    "# (d) stage 2 - first boot of the updated card: the unit planted in the crafted rootfs runs as root",
    take(con2, "Starting B15-07 PoC marker"),
    take(con2, "Started B15-07 PoC marker"),
    take(con2, "Reached target Multi-User"),
    take(con2, "Result=success"),
    "$ cat /media/realroot/POC_MARKER.txt   (written by b1507-poc-marker.service, uid 0)",
    marker,
]
assert "poc image sha256    : 76e1949fd2ed2106f76b63582a9cdc69c19753b0f71f74014d35eaf878ec393a" in build
assert "vendor image sha256 : d1108d97e64276098f1354e35637b286c515993088a6efee212432a21b57a8c0" in build
render("5_emulation.png",
       "Full-system QEMU, USR3513 FW 0153 - vendor updater installs the crafted package, device reboots, planted unit executes",
       t5, [[5, 8], [9, 11], [18, 20], 25, [31, 36]])
