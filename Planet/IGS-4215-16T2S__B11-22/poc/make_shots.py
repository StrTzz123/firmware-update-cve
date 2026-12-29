#!/usr/bin/env python3
"""B11-22: render the report screenshots with tools/shot/shot.py from real evidence (no hand-written content).

  image/1.png            libsal.so.0.0 sal_sys_fwImageCrc32_check          (poc/evidence/dis_sal_sys_fwImageCrc32_check.txt)
  image/2.png            libfds magic constant + httpupload.cgi main        (poc/evidence/dis_fds_*.txt, dis_main.txt)
  image/3.png            handler handleUpgradeFw + libsal sal_sys_fwImage_write (poc/evidence/dis_handleUpgradeFw.txt, dis_sal_sys_fwImage_write.txt)
  image/4_emulation.png  host side of the PoC run                           (poc/evidence/l1_run.txt: HTTP results)
  image/5_emulation.png  guest side of the PoC run                          (poc/evidence/l1_console.log: serial console state dumps)

usage: python3 -I make_shots.py <report_dir>
"""
import json
import os
import re
import subprocess as sp
import sys

SHOT = os.path.expanduser("~/FirmwareUpdateAudit/tools/shot/shot.py")


class Snippet:
    """Lines assembled from evidence files; `hl` marks the lines that get the red box."""

    def __init__(self):
        self.rows = []                                            # (text, hl)

    def add(self, lines, hl=False, first=None, last=None):
        """Append whole files, or selected line ranges; an '; ...' line marks omitted instructions between ranges."""
        last_addr = None
        for i, text in enumerate(lines):
            if first is not None and not (first - 1 <= i <= last - 1):
                continue
            text = text.rstrip("\n")
            m = re.match(r"([0-9a-f]{8}) ", text)
            if first is not None and m and last_addr is not None and int(m.group(1), 16) != last_addr + 4 \
                    and self.rows and self.rows[-1][0] != "; ...":
                self.rows.append(("; ...", False))
            if m:
                last_addr = int(m.group(1), 16)
            self.rows.append((text, hl))
        return self

    def file(self, path, first=None, last=None, hl=False):
        return self.add(open(path).read().split("\n"), hl, first, last)

    def text(self, s, hl=False):
        for line in s.split("\n"):
            self.rows.append((line, hl))
        return self

    def render(self, out, title):
        ranges, start = [], None
        for n, (_, hl) in enumerate(self.rows, 1):
            if hl and start is None:
                start = n
            if not hl and start is not None:
                ranges.append([start, n - 1])
                start = None
        if start is not None:
            ranges.append([start, len(self.rows)])
        while self.rows and not self.rows[-1][0].strip():
            self.rows.pop()
        code = "\n".join(t for t, _ in self.rows) + "\n"
        spec = os.path.splitext(out)[0] + ".spec.json"
        json.dump({"output": out, "lang": "text", "start_line": 1, "hl_lines": ranges, "title": title, "code": code},
                  open(spec, "w"), indent=1)
        r = sp.run([sys.executable, SHOT, spec], capture_output=True, text=True)
        os.remove(spec)
        html = os.path.splitext(out)[0] + ".html"
        if os.path.exists(html):
            os.remove(html)
        print("%-28s %3d lines, %d red boxes: %s" % (os.path.basename(out), len(self.rows), len(ranges), (r.stdout + r.stderr).strip()[:80]))
        return r.returncode


def ev(name):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", name)


def static(img):
    s = Snippet().file(ev("dis_sal_sys_fwImageCrc32_check.txt"))
    for n in range(len(s.rows)):
        a = s.rows[n][0][:8]
        if not re.match(r"[0-9a-f]{8}$", a):
            s.rows[n] = (s.rows[n][0], False)
            continue
        v = int(a, 16)
        hl = (0x2ab60 <= v <= 0x2ab7c) or v == 0x2ab98 or (0x2ab9c <= v <= 0x2abb8) or v == 0x2abd8 \
            or (0x2abdc <= v <= 0x2abe0) or (0x2ac30 <= v <= 0x2ac3c) or (0x2ac78 <= v <= 0x2ac80)
        s.rows[n] = (s.rows[n][0], hl)
    s.render(os.path.join(img, "1.png"), "sqfs/lib/libsal.so.0.0 : sal_sys_fwImageCrc32_check @ 0x2aae4 - the only firmware image gate: "
              "magic 0x83800000 + two plain CRC32 values")

    s = Snippet().file(ev("dis_fds_sys_firmwareMagicNumber_ret.txt"), 5, 6).text("", False)
    cgi = open(ev("dis_main.txt")).read().split("\n")
    for first, last in ((63, 65), (88, 96), (115, 125), (126, 134), (148, 151), (155, 157), (169, 171), (176, 183)):
        s.add(cgi, False, first, last)
    key = {0x5b24, 0x4078f0, 0x407970, 0x407988, 0x4079c0, 0x4079cc, 0x407a48}   # constant, both checks, truncate, messages
    for n, (text, _) in enumerate(s.rows):
        if re.match(r"[0-9a-f]{8} ", text) and int(text[:8], 16) in key:
            s.rows[n] = (text, True)
    s.render(os.path.join(img, "2.png"), "sqfs/lib/libfds.so.0.0 : fds_sys_firmwareMagicNumber_ret @ 0x5b20  and  sqfs/home/web/cgi-bin/"
              "httpupload.cgi : main @ 0x4076fc (staged file -> check -> truncate -> check -> hand-over to polld)")

    s = Snippet().text("; --- sqfs/bin/handler : handleUpgradeFw @ 0x407050 (run by polld as \"handler -f fwupgrade\")")
    h = open(ev("dis_handleUpgradeFw.txt")).read().split("\n")
    for first, last, hl in ((11, 15, False), (22, 23, False), (28, 29, False), (30, 44, True)):
        s.add(h, hl, first, last)                                  # red: sleep -> sal_sys_fwImage_write, nothing re-checked
    s.text("; --- sqfs/lib/libsal.so.0.0 : sal_sys_fwImage_write @ 0x2b304 (no magic / CRC / signature check inside)")
    w = open(ev("dis_sal_sys_fwImage_write.txt")).read().split("\n")
    for first, last, hl in ((44, 46, False), (62, 64, True), (89, 94, True), (124, 128, True), (164, 167, True),
                            (193, 199, True), (215, 219, True)):
        s.add(w, hl, first, last)
    s.render(os.path.join(img, "3.png"), "sqfs/bin/handler : handleUpgradeFw @ 0x407050  and  sqfs/lib/libsal.so.0.0 : "
              "sal_sys_fwImage_write @ 0x2b304 - the accepted file goes straight to MEMERASE + write()")


def console_block(log, begin, end):
    out, on = [], False
    for line in open(log, errors="replace").read().replace("\r", "").split("\n"):
        if line.startswith(begin):
            on = True
        if on:
            if re.match(r"\s+\d+ root\s+(IW|SW)", line) or "[kworker" in line or "ksmd" in line or " sh /lab/state.sh" in line \
                    or line.endswith(" ps") or line == "  PID  Uid     VmSize Stat Command" or line == "--- processes:":
                continue
            out.append(line)
        if on and line.startswith(end):
            break
    return out


def emulation(img):
    run = [l.rstrip("\n") for l in open(ev("l1_run.txt"))]
    s = Snippet()
    for line in run:
        if " qemu: " in line:
            line = line[:118] + " ...(full command in poc/evidence/l1_qemu.cmd)"
        s.text(line, hl=("body says" in line or "GET " in line))
    s.render(os.path.join(img, "4_emulation.png"), "QEMU full-system run, host side (poc/emu/run_l1.py log): firmware Boa + httpupload.cgi, "
              "POSTs sent without cookie or Authorization header")

    posted = [l for l in run if "md5 425c2c1e" in l and "POST" in l][0]
    s = Snippet().text(posted, True).text("")
    for line in console_block(ev("l1_console.log"), "=== STATE 3_evil begin", "=== STATE 3_evil end ==="):
        s.text(line, hl=("tmp_vmlinux.bix" in line and "rw" in line) or "425c2c1e" in line or line.strip() == "evil.bix<<EOF"
               or "handler -f fwupgrade" in line)
    s.text("")
    for line in console_block(ev("l1_console.log"), "=== STATE 1_badcrc begin", "=== STATE 1_badcrc end ==="):
        if "tmp_vmlinux.bix" in line or "http_write2filename" in line or "e6f9e88e" in line or line.startswith("=== STATE"):
            s.text(line, hl=("http_write2filename" in line or "e6f9e88e" in line))
    s.text("; (/tmp/tmp_vmlinux.bix after a finished attempt = the 0x700000-byte NUL placeholder written by sal_sys_fwImageSaveMem_gen,")
    s.text(";  md5 e6f9e88e31a7725d438502267ca44d8e = md5 of 7340032 zero bytes; /tmp/http_write2filename is only written when both checks pass)")
    s.render(os.path.join(img, "5_emulation.png"), "QEMU full-system run, guest side (serial console of the emulated switch): forged evil.bix "
              "stored byte-identical and handed to the vendor upgrade job; tampered image without CRC fix-up rejected")


def main():
    img = os.path.join(os.path.abspath(sys.argv[1]), "image")
    os.makedirs(img, exist_ok=True)
    which = sys.argv[2] if len(sys.argv) > 2 else "all"
    rc = 0
    if which in ("all", "static"):
        static(img)
    if which in ("all", "emulation"):
        rc |= emulation(img) or 0
    sys.exit(rc)


if __name__ == "__main__":
    main()
