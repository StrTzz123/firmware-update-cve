#!/usr/bin/env python3
"""Render the README screenshots of the B12-20 report from the archived real evidence
(poc/emu/logs/*) with tools/shot/shot.py. Nothing is retyped: every line comes from a log file.

Usage: python3 -I poc/emu/make_shots.py
"""
import os
import subprocess
import sys
from pathlib import Path

POC = Path(__file__).resolve().parent
R = POC.parent.parent
LOGS = POC / "logs"
IMG = R / "image"
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"


def read(name):
    return (LOGS / name).read_text(encoding="utf-8", errors="replace")


def lines(text):
    return text.split("\n")


def ssh_output(name):
    """Output part of an ssh log: everything after the recorded argv line (kept verbatim)."""
    ls = lines(read(name))
    assert ls[0].startswith("$ "), ls[0]
    body = ls[1:]
    while body and body[-1] == "":
        body.pop()
    return body


def between(ls, first, last):
    a = next(i for i, l in enumerate(ls) if first in l)
    b = next(i for i, l in enumerate(ls) if i >= a and last in l)
    return ls[a:b + 1]


def hl(text, *needles):
    """1-based numbers of the first line containing each needle."""
    out = []
    for n in needles:
        out.append(ln(text, n))
    return out


def ln(text, needle, start=1):
    """1-based number of the first line at or after `start` that contains needle."""
    for i, l in enumerate(text.split("\n")):
        if i + 1 >= start and needle in l:
            return i + 1
    raise AssertionError(needle)


console = lines(read("run2-console.log").replace("\r", ""))
boot_seq = between(console, "udhcpc: lease of 10.0.2.15", "buildroot login:")
serial = lines(read("run2-serial_login.log").replace("\r", ""))
while serial and serial[-1] == "":
    serial.pop()
ssh_good, ssh_bad, ssh_write = (ssh_output(f"run2-ssh_{n}.log") for n in
                                ("default_password", "wrong_password", "persistent_write"))
img4 = "\n".join(boot_seq + ssh_good + ssh_bad) + "\n"
img5 = "\n".join(ssh_write + serial) + "\n"

S50 = lines(read("S50dropbear.vendor"))
s50_body = "\n".join(S50[5:35]) + "\n"          # lines 6-35 (start() function)
static = read("static_verification.txt")
surface = read("boot_surface.txt")
# hash read from the image, crypt() match, openssl passwd output
hl1 = [ln(static, "root:$5$"), ln(static, "True $5$"), ln(static, "$5$basiA.kc$", ln(static, "$ openssl passwd"))]

specs = [
    {
        "output": str(IMG / "1.png"), "lang": "text", "start_line": 1,
        "hl_lines": [[i, i] for i in hl1],
        "title": "rootfs /etc/shadow:1, read from partition 2 of the image — fixed root hash equals crypt('olimex') "
                 "(real server output of poc/emu/verify_static.sh)",
        "code": static,
    },
    {
        "output": str(IMG / "2.png"), "lang": "bash", "start_line": 6,
        "hl_lines": [[10, 10], [32, 33]],
        "title": "rootfs /etc/init.d/S50dropbear:6-35 — dropbear is started at every boot with only -R "
                 "(no -w / -g / -s restriction)",
        "code": s50_body,
    },
    {
        "output": str(IMG / "3.png"), "lang": "text", "start_line": 1,
        "hl_lines": [[2, 2], [11, 13], [18, 19]],
        "title": "Boot-time exposure — /etc/inittab:18, rcS:7,23, S50dropbear:10,32-33, "
                 "/etc/network/interfaces:6-7 (real output of poc/emu/boot_surface.sh)",
        "code": surface,
    },
    {
        "output": str(IMG / "4_emulation.png"), "lang": "text", "start_line": 1,
        "hl_lines": [[i, i] for i in hl(img4, "Starting dropbear sshd: OK", "uid=0(root) gid=0(root)",
                                        "Permission denied (publickey,password).")],
        "title": "Full-system QEMU, run 2 (2026-12-28 22:27 +08:00): guest serial console, then "
                 "ssh root@127.0.0.1:<hostfwd :22> with 'olimex' (uid=0) and with a wrong password (denied)",
        "code": img4,
    },
    {
        "output": str(IMG / "5_emulation.png"), "lang": "text", "start_line": 1,
        "hl_lines": [[i, i] for i in hl(img5, "/etc/poc_b12_20", "POC_MARKER", "uid=0(root) gid=0(root)")],
        "title": "Same VM, run 2: writes from the SSH root session into the rootfs and the boot partition, "
                 "then serial-console login root/olimex",
        "code": img5,
    },
]
if __name__ == "__main__":
    IMG.mkdir(exist_ok=True)
    for spec in specs:
        path = Path(spec["output"]).with_suffix(".json")
        path.write_text(__import__("json").dumps(spec, indent=1))
        subprocess.run([sys.executable, str(SHOT), str(path)], check=True)
        path.unlink()
        Path(spec["output"]).with_suffix(".html").unlink(missing_ok=True)
