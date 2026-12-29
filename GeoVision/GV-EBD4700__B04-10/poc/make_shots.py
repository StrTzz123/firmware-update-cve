#!/usr/bin/env python3
"""Render the screenshots of the B04-10 report from real firmware content and real logs.

usage: make_shots.py <report_dir> <unpacked dir (poc/unpack.py output)> <run_pos dir> <run_neg dir>

Static shots come from the unpacked firmware, emulation shots from the serial console logs
written by poc/emu/run_vm.py (copies in poc/emu/logs). Console lines are only selected and
cleaned (CR and ANSI colour codes removed, runs of blanks collapsed, lines longer than 118
characters folded); lines starting with "[make_shots.py]" are annotations.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
rd, unp, pos, neg = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4])
img = rd / "image"
img.mkdir(exist_ok=True)
rootfs = unp / "rootfs"
ANSI = re.compile(r"\x1b\[[0-9;]*m")
NOTE = "[make_shots.py] same forged images, VERSION MD5 lines left as shipped (_work/run_neg/console.log):"


def render(name, title, lines, hl_terms, lang="text", start_line=1):
    out = img / name
    spec_path = str(out) + ".json"
    hl = [start_line + i for i, l in enumerate(lines) if any(t in l for t in hl_terms)]
    Path(spec_path).write_text(json.dumps({"output": str(out), "lang": lang, "start_line": start_line,
                                           "hl_lines": hl, "title": title, "code": "\n".join(lines) + "\n"}))
    r = subprocess.run(["python3", SHOT, spec_path], capture_output=True, text=True)
    Path(spec_path).unlink()
    print("%s: %d lines, highlighted %s, rc=%d" % (name, len(lines), hl, r.returncode))


def lines_of(path, first, last, enc="gb18030"):
    txt = path.read_bytes().replace(b"\r", b"").decode(enc, errors="replace")
    return "\n".join(l.rstrip() if l.strip() else "" for l in txt.split("\n")[first - 1:last])


def strings(path, rx, n=4):
    out = subprocess.run(["strings", "-a", "-n", str(n), "-t", "x", str(path)], capture_output=True, text=True).stdout
    return [l.rstrip() for l in out.split("\n") if re.search(rx, l)]


def fold(l, width=118):
    if len(l) <= width:
        return [l]
    cut = l.rfind(" ", 0, width)
    return [l[:cut]] + fold("    " + l[cut + 1:], width)


def console(path):
    ls = ANSI.sub("", path.read_bytes().replace(b"\r", b"").decode("utf-8", errors="replace")).split("\n")
    s = next(i for i, l in enumerate(ls) if l.startswith("=== B04-10 LAB start"))
    e = next(i for i, l in enumerate(ls) if l.startswith("=== B04-10 LAB DONE"))
    out = []
    for l in ls[s:e + 1]:
        out += fold(re.sub(r" {2,}", " ", l.rstrip()))
    return out


def pick(lines, rx):
    return [l for l in lines if re.search(rx, l)]


def between(lines, start_rx, stop_rx):
    s = next(i for i, l in enumerate(lines) if re.search(start_rx, l))
    e = next((i for i, l in enumerate(lines) if i > s and re.search(stop_rx, l)), len(lines))
    return lines[s:e]


# 1. the boot-time updater: MD5 from the package's own VERSION, then nandwrite (core code, red boxes)
render("1.png", "/program/bin/update_usb:22-74 (vendor shell script, GB18030 comments shown as UTF-8)",
       lines_of(rootfs / "program/bin/update_usb", 22, 74).split("\n"),
       ["MD5_UIMAGE_SRC", "MD5_PROGRAM_SRC", "if [ \"$MD5_UIMAGE_SRC\"", "flash_eraseall /dev/mtd_kernel", "nandwrite -p /dev/mtd_kernel",
        "flash_eraseall /dev/mtd_program", "nandwrite -p /dev/mtd_program"], lang="bash", start_line=22)

# 2. the main updater: its only integrity check is md5sum against VERSION (real strings output, file offsets)
sel = strings(rootfs / "program/bin/update_move",
              r" md5sum|VER_COMP|chkSum|checksum fail|force update|nandwrite -p|flash_eraseall /dev/mtd_(kernel|program)$")
render("2.png", "strings -a -n 4 -t x /program/bin/update_move (ARM ELF, NEEDED: libpthread, libm, libc only; offsets are file offsets)",
       sel, ["md5sum", "VER_COMP", "chkSum", "checksum fail"])

# 3. emulation: update_usb, positive run then the negative control (serial console of the VMs)
FULL = (r"^=== B04-10 RUN A|/dev/mtd_kernel -> /dev/mtd0$|^update_usb start|^detect a usb.bin|^ready for update|^update success|^md5sum fail"
        r"|MD5 values read|^VER_COMP|MD5 computed|^MD5\(/tmp|read-back of|first 3198 pages|B04-10 forged ke")
PART = r"^=== B04-10 RUN B|^ready for update|^update success|^md5sum fail|read-back of the program|whole file"
pc, nc = console(pos / "console.log"), console(neg / "console.log")


def usb_excerpt(c):
    a = between(c, r"^=== B04-10 RUN A", r"^=== B04-10 RUN B")
    b = between(c, r"^=== B04-10 RUN B", r"^=== B04-10 RUN C")
    return [c[0]] + pick(a, FULL) + pick(b, PART)


lines = usb_excerpt(pc) + [NOTE] + usb_excerpt(nc)
render("3_emulation.png", "qemu-system-arm serial console (_work/run_pos/console.log, then the control run): unmodified vendor /program/bin/update_usb running as root",
       lines, ["ready for update", "update success!", "read-back of", "md5sum fail"])

# 4. emulation: update_move (command shape used by mwareserver), positive run then the negative control
C = (r"^=== B04-10 RUN C|uploaded package|^VER_COMP|^MD5\(/tmp/update|vendor command for the image named|^web update|Update  Version|Kernel bUpdate"
     r"|chkSum|checksum fail|md5\.out:|read-back of|first 3198 pages|whole file|Update failed|Update success|InnerVer")


def move_excerpt(c):
    return pick(c[next(i for i, l in enumerate(c) if l.startswith("=== B04-10 RUN C")):], C)


lines = move_excerpt(pc) + [NOTE] + move_excerpt(nc)
render("4_emulation.png", "qemu-system-arm serial console (_work/run_pos/console.log, then the control run): vendor /tmp/bin/update = /program/bin/update_move running as root",
       lines, ["chkSum OK", "chkSum Fail", "read-back of", "Update success"])

# 5. U-Boot: network update without authentication, boot chain protected by CRC32 only
sel = strings(unp / "package/u-boot.bin",
              r"update image via|CheckNeedUpdate|auto update flag|setenv serverip 192|Verifying Checksum|Bad Data CRC|Bad Magic|Bad Header Checksum|^ *[0-9a-f]+ U-Boot 20", n=5)
sel += ["[make_shots.py] long line folded: bootargs=mem=512M console=ttyAMA0,115200 mtdparts=hinand:1M(boot),9M(kernel),90M(program),1M(cliinfo),1M(clibak),",
        "[make_shots.py]                     1M(mtd_runtime),16M(config),8M(calibration),512K(update),-(other)   (file offset 0x3de78)"]
render("5.png", "strings -a -n 5 -t x u-boot.bin (offsets are file offsets)", sel,
       ["Verifying Checksum", "Bad Data CRC", "update image via", "auto update flag", "setenv serverip"])
