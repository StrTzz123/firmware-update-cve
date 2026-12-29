#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py from real firmware files and real run logs.

Usage:
  python3 -I make_shots.py --unpack <dir with root/ and slcore/ trees> [--runs <dir with run_*/>]
                            --out <image dir>
Every "code" string is read from the extracted firmware or from a captured log; nothing is typed by hand.
"""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
PASSWORD = "irX[T[g:wQkkH4Hia7Q_F"


def render(spec, out_dir):
    spec = dict(spec)
    png = Path(out_dir).resolve() / spec.pop("output")
    spec["output"] = str(png)
    tmp = png.with_suffix(".spec.json")
    tmp.write_text(json.dumps(spec))
    p = subprocess.run([sys.executable, "-I", SHOT, str(tmp)], capture_output=True, text=True, timeout=180)
    info = [l for l in (p.stdout + p.stderr).splitlines() if "WROTE" in l or "rror" in l]
    print(png.name, "rc=%d" % p.returncode, info[-1:], "max line len", max(len(l) for l in spec["code"].splitlines()))
    tmp.unlink()
    png.with_suffix(".html").unlink(missing_ok=True)


def lines(path, first, last):
    return "".join(open(path, encoding="latin1").read().splitlines(keepends=True)[first - 1:last])


KEY = ("B08-24 LAB boot", "INIT: Entering runlevel", "check-integrity.sh: /etc/shadow.new found",
       "Patch passwords from old shadow", "Patch password for user root", "No root password set",
       "Root password set", "Starting OpenBSD Secure Shell server", "=== B08-24 snapshot 25 (",
       "[shadow]", "[shadow.new", "[sshd_config]", "[listeners]", "=== B08-24 snapshot 25 done")


def key_console(run):
    """Decisive serial-console lines of one boot: from the lab init up to the second observer snapshot."""
    text = (Path(run) / "console.log").read_text(encoding="latin1")
    keep, on, missing = [], False, 0
    for l in text.splitlines():
        if l.startswith("B08-24 LAB boot"):
            on = True
        if not on:
            continue
        l = l.rstrip()
        if "cat: can't open '/etc/shadow'" in l:
            missing += 1
            if missing == 1:
                keep.append(l + "    (once per account of shadow.new, see below)")
            continue
        if l == "*" or l.startswith(KEY):
            keep.append(l)
        if l.startswith("=== B08-24 snapshot 25 done"):
            break
    return [l.replace("    (once per account of shadow.new, see below)", "   (x%d)" % missing) for l in keep]


def ssh_lines(path):
    """Captured ssh transcript; the long command line is continued with a backslash for display only."""
    out = []
    for l in Path(path).read_text().rstrip().splitlines():
        if " root@127.0.0.1 " in l and len(l) > 110:
            a, b = l.split(" root@127.0.0.1 ", 1)
            out += [a + " root@127.0.0.1 \\", "    " + b]
        else:
            out.append(l)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unpack", required=True)
    ap.add_argument("--runs")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    U = Path(a.unpack)
    R = U / "root"
    os.makedirs(a.out, exist_ok=True)
    fw = "Solar-Log Base 6.4.3_178 (B08-24), record b:/temp/root.ubifs"

    # 1: the vulnerable script
    f = R / "etc/init.d/checkrootlogin.sh"
    render({"output": "1.png", "lang": "bash", "start_line": 3,
            "code": lines(f, 3, 13), "hl_lines": [7, [11, 12]],
            "title": "etc/init.d/checkrootlogin.sh:3-13 - %s" % fw}, a.out)

    # 2: how the root entry becomes empty: shipped shadow.new + vendor merge logic (S02check-integrity.sh)
    sh = (R / "etc/shadow").read_text().splitlines()[0]
    shn = (R / "etc/shadow.new").read_text().splitlines()[0]
    ci = (R / "etc/init.d/check-integrity.sh").read_text().splitlines()
    code = ["$ grep -n '^root:' etc/shadow etc/shadow.new",
            "etc/shadow:1:" + sh + "        <- factory root entry: hash '*' (locked)",
            "etc/shadow.new:1:" + shn + "         <- shipped merge source: EMPTY password field", "",
            "etc/init.d/check-integrity.sh (etc/rc5.d/S02check-integrity.sh, runs before sshd):"]
    first = len(code) + 1
    for n in (12, 16, 18, 20, 21, 23, 25, 26, 39, 40):
        code.append("%3d  %s" % (n, ci[n - 1]))
    code.append("...")
    for n in (43, 44, 80, 81, 82):
        code.append("%3d  %s" % (n, ci[n - 1]))
    last_merge = len(code)
    hit = subprocess.run(["grep", "-rlF", PASSWORD, "root", "slcore"], cwd=U, capture_output=True, text=True).stdout.split()
    off = subprocess.run(["grep", "-b", "-o", "root:irX", hit[0]], cwd=U, capture_output=True, text=True).stdout.strip()
    code += ["", "$ grep -rlF '<default password>' root slcore      # whole root.ubifs + slcore.ubifs trees",
             " ".join(hit)] + ["$ grep -b -o 'root:irX' %s" % hit[0], off]
    render({"output": "2.png", "lang": "text", "start_line": 1, "code": "\n".join(code) + "\n",
            "hl_lines": [3, last_merge - 1, last_merge, len(code)],
            "title": "etc/shadow, etc/shadow.new, etc/init.d/check-integrity.sh:12-83 - %s" % fw}, a.out)

    # 3: sshd configuration and boot order (real command output on the extracted rootfs)
    out = []
    for c in ["grep -n -E '^(PermitRootLogin|UsePAM)' etc/ssh/sshd_config",
              "ls etc/rc5.d | grep -E 'check-integrity|sshd|checkrootlogin'",
              "grep -n initdefault etc/inittab",
              "grep -c -E 'sshd|22' etc/init.d/iptables_init; echo '(rules touching sshd or port 22)'",
              "sha256sum etc/init.d/checkrootlogin.sh"]:
        p = subprocess.run(["bash", "-c", c], cwd=R, capture_output=True, text=True)
        out.append("$ cd <root.ubifs tree> && " + c)
        out += p.stdout.rstrip("\n").splitlines()
    code = "\n".join(out) + "\n"
    n = code.splitlines()
    hl = [i + 1 for i, l in enumerate(n) if l.startswith(("38:PermitRootLogin", "S09sshd", "S60checkrootlogin"))]
    render({"output": "3.png", "lang": "text", "start_line": 1, "code": code, "hl_lines": hl,
            "title": "etc/ssh/sshd_config, etc/rc5.d, etc/inittab, etc/init.d/iptables_init - %s" % fw}, a.out)

    if a.runs:
        runs = Path(a.runs)
        head = ["# qemu-system-arm -M mcimx6ul-evk -m 512M -accel tcg -kernel <vendor zImage 6.12.85> -dtb <vendor DTB>",
                "#   -initrd boot_pristine.cpio -append 'console=ttymxc0,115200 rdinit=/lab/start ...'",
                "#   -nic user,restrict=on,net=192.168.76.0/24,dhcpstart=192.168.76.10,hostfwd=tcp:127.0.0.1:PORT-:22",
                "# boot_pristine.cpio = vendor root + slcore, byte-identical (+ /lab/start -> exec /sbin/init, /lab/watch)",
                "# --- serial console ---"]
        ctl = key_console(runs / "run_control")
        ssh = ssh_lines(runs / "run_control/ssh_default_pw.txt")
        code = "\n".join(head + ctl + ["", "# --- host: ssh root@127.0.0.1 -p PORT, password = hard-coded default ---"] + ssh) + "\n"
        n = code.splitlines()
        hl = [i + 1 for i, l in enumerate(n) if l in ("*", "Root password set")]
        hl += [i + 1 for i, l in enumerate(n) if "Permission denied" in l or l.startswith("ssh exit code")]
        render({"output": "4_emulation.png", "lang": "text", "start_line": 1, "code": code, "hl_lines": hl,
                "title": "Emulation, control boot (pristine image): default password not applied, root SSH login refused"},
               a.out)

        head[1] = head[1].replace("boot_pristine.cpio", "boot_dropshadow.cpio")
        head[3] = "# boot_dropshadow.cpio = the same archive minus etc/shadow (only difference) -> trigger"
        trg = key_console(runs / "run_trigger")
        ssh = ssh_lines(runs / "run_trigger/ssh_default_pw.txt")
        wrong = ssh_lines(runs / "run_trigger/ssh_wrong_pw.txt")
        code = "\n".join(head + trg + ["", "# --- host: ssh root@127.0.0.1 -p PORT, password = hard-coded default ---"] + ssh
                         + ["", "# --- same sshd, a wrong password ---"] + wrong) + "\n"
        n = code.splitlines()
        hl = [i + 1 for i, l in enumerate(n) if "No root password set" in l or l.startswith("[shadow] root::")]
        hl += [i + 1 for i, l in enumerate(n) if "uid=0(root)" in l or l.startswith("ssh exit code")]
        render({"output": "5_emulation.png", "lang": "text", "start_line": 1, "code": code, "hl_lines": hl,
                "title": "Emulation, trigger boot (image without etc/shadow): vendor boot sets the default, root SSH login succeeds"},
               a.out)


if __name__ == "__main__":
    main()
