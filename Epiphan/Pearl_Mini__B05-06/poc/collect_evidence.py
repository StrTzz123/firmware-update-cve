#!/usr/bin/env python3
"""Copy the reproduction evidence into emulation_evidence/up2date_run/ and write the
screenshot specs for tools/shot/shot.py.

usage: python3 -I collect_evidence.py <report_dir>
Reads <report_dir>/_work/repro (written by poc/reproduce.sh) and the extracted rootfs in
<report_dir>/_work/rootfs. Console excerpts keep the line numbers of console.log (CR and ANSI
colour codes stripped); lines longer than LIMIT characters are cut and marked.
"""
import json
import re
import shutil
import sys
from pathlib import Path

R = Path(sys.argv[1]).resolve()
W = R / "_work/repro"
E = R / "emulation_evidence/up2date_run"
S = R / "_work/shots"
LIMIT = 112
ansi = re.compile(rb"\x1b\[[0-9;]*m")
E.mkdir(parents=True, exist_ok=True)
S.mkdir(parents=True, exist_ok=True)


def copy(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)


for name in ("poc_build.txt", "disk.log", "sample.sha256"):
    copy(W / name, E / name)
copy(R / "poc/reproduce.sh", E / "commands.sh")
for boot in ("boot1", "boot2"):
    copy(W / "emu" / (boot + ".log"), E / (boot + ".log"))
    for name in ("console.log", "qemu.argv", "ports.txt", "qemu.version", "qemu.stderr",
                 "ss-during.txt", "ss-after.txt", "http-get-root.txt", "http-get-root.trace"):
        copy(W / "emu" / boot / name, E / boot / name)
copy(W / "emu/readback.txt", E / "readback.txt")


def console_lines(boot):
    raw = (W / "emu" / boot / "console.log").read_bytes().replace(b"\r", b"")
    return [ansi.sub(b"", l).decode("utf-8", "replace").rstrip() for l in raw.split(b"\n")]


def excerpt(boot, first, last, width=LIMIT):
    """Numbered console lines; returns (text, number of over-long lines that were cut)."""
    lines = console_lines(boot)
    out, n = [], 0
    for n_ in range(first, last + 1):
        l = lines[n_ - 1]
        if len(l) > width:
            l, n = l[:width - 12] + " ...[cut]", n + 1
        out.append(l)
    return "\n".join(out) + "\n", n


def spec(name, title, code, start, hl, lang="text"):
    out = (R / "image" / name).resolve()
    (S / (name.replace(".png", ".json"))).write_text(json.dumps({
        "output": str(out), "lang": lang, "start_line": start, "hl_lines": hl,
        "title": title, "code": code}, indent=1))
    print("%-20s %3d lines, widest %d chars" % (name, code.count("\n"), max(len(l) for l in code.splitlines())))


def cut(lines, width=136):
    """Shorten over-long lines (counted in the title) so the PNG stays readable."""
    out, n = [], 0
    for l in lines:
        if len(l) > width:
            l, n = l[:width - 12] + " ...[cut]", n + 1
        out.append(l)
    return out, n


# --- static code (real files of the extracted firmware) ---
upd, n_cut = cut((R / "_work/rootfs/etc/scripts/unlocked/up2date").read_text().splitlines()[165:229])
spec("1.png", "rootfs/etc/scripts/unlocked/up2date:166-229 — the only integrity check is md5sum -c against the "
     "manifest shipped inside the package; pre/post hooks are sourced as root (%d long comment line cut)"
     % n_cut,
     "\n".join(upd) + "\n", 166, [170, 197, 218, 224, 228], "bash")

php = (R / "_work/rootfs/wui/wwwroot/api/system.firmware.php").read_text().splitlines()
spec("2.png", "rootfs/wui/wwwroot/api/system.firmware.php:39-67 — POST /api/system/firmware runs the vendor "
     "updater as root (msudo) on the uploaded file, then reboots by default",
     "\n".join(php[38:67]) + "\n", 39, [39, 44, [62, 66]], "php")

init = (R / "_work/bz/root/init").read_text().splitlines()
spec("3.png", "linux (bzImage) built-in initramfs, /init:214-249 upgrade_rootfs() — activation stage writes "
     "whatever rootfs.sfs up2date staged in /boot straight onto the root device",
     "\n".join(init[213:249]) + "\n", 214, [[228, 231], [243, 244], 248], "bash")

# --- emulation (real serial console of the reproduction run) ---
b1, c1 = excerpt("boot1", 344, 428)
(E / "boot1_lab.txt").write_text(b1)
spec("4_emulation.png", "QEMU full system, boot 1, serial console.log:344-428 — vendor /sbin/up2date as root: "
     "[A] stale MD5 rejected (exit 5), [B] crafted package accepted, unlisted up2date.post run as root (exit 0); "
     "%d lines >%d chars cut" % (c1, LIMIT),
     b1, 344, [345, [354, 355], [364, 369], 405, [414, 415], 417, [424, 428]])

b2, c2 = excerpt("boot2", 321, 382)
(E / "boot2_lab.txt").write_text(b2)
spec("5_emulation.png", "QEMU full system, boot 2 (cold boot of the same disk), serial console.log:321-382 — "
     "stock /init installs the staged image without any check; marker of the root payload persists in /boot"
     + ("; %d lines cut" % c2 if c2 else ""),
     b2, 321, [[322, 324], 356, 361, 369, 379])

rb = (W / "emu/readback.txt").read_text().splitlines()
(E / "readback_short.txt").write_text("\n".join(rb[:5] + rb[24:27]) + "\n")
print("evidence copied to", E)
