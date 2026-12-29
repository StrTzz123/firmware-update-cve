#!/usr/bin/env python3
"""Render the report screenshots with tools/shot/shot.py from REAL firmware / evidence text.

usage: make_shots.py ROOTFS EVIDENCE_DIR SHOT_PY OUT_IMAGE_DIR
  ROOTFS        extracted firmware root filesystem (read-only use)
  EVIDENCE_DIR  report_dir/emulation_evidence (Codex full-system run)
The netflash transcript is read from poc/emu/netflash_poc.log next to this script.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def lines_of(path):
    return open(path, encoding="utf-8", errors="replace").read().split("\n")


def squeeze(s):
    return re.sub(r" {2,}", " ", s.rstrip())


def render(shot_py, out_png, lang, start_line, code_lines, hl_sel, title):
    """hl_sel: list of functions line->bool (absolute line numbers are computed here)."""
    code = "\n".join(code_lines)
    print("  lines=%d longest=%d" % (len(code_lines), max(len(x) for x in code_lines + [title])))
    hl = [start_line + i for i, l in enumerate(code_lines) if any(f(i, l) for f in hl_sel)]
    assert hl, "nothing selected for " + title
    spec = {"output": out_png, "lang": lang, "start_line": start_line, "hl_lines": hl,
            "title": title, "code": code}
    sp = out_png + ".spec.json"
    json.dump(spec, open(sp, "w"), ensure_ascii=False, indent=1)
    r = subprocess.run([sys.executable, "-I", shot_py, sp], capture_output=True, text=True)
    m = re.search(r"WROTE.*", r.stdout + r.stderr)
    print(os.path.basename(out_png), "|", (m.group(0) if m else r.stdout[-200:] + r.stderr[-300:]))
    for extra in (sp, out_png[:-4] + ".html"):
        if os.path.exists(extra):
            os.remove(extra)


def main():
    rootfs, ev, shot_py, out = sys.argv[1:5]
    os.makedirs(out, exist_ok=True)

    # ---------- 1: netflash checksum routine (disassembly of the real binary)
    d = subprocess.run(["llvm-objdump", "-d", "--start-address=0x13774", "--stop-address=0x138d4",
                        os.path.join(rootfs, "bin", "netflash")], capture_output=True, text=True).stdout
    ins = {}
    for l in d.split("\n"):
        m = re.match(r"\s+([0-9a-f]+):\s+([0-9a-f]{8})\s+(.*)", l)
        if m:
            txt = re.sub(r"\s+<[^>]*>", "", m.group(3))
            txt = re.sub(r"\s+@.*$", "", txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            ins[int(m.group(1), 16)] = "%05x:  %-8s %s" % (int(m.group(1), 16), m.group(2), txt)

    def rng(a, b):
        return [ins[a] for a in range(a, b + 1, 4) if a in ins]

    c = ["; /bin/netflash v2.2.0 (ARMv7 EABI5 hard-float, uClibc), vaddr = file offset + 0x8000"]
    c += ["; ---- 0x13774: sum of bytes [r0 .. r0+r1), plain 8-bit adds, result in r0"]
    c += rng(0x13774, 0x13794)
    c += ["; ---- 0x13798: the image check, called from 0xae88 unless -n is given.",
          ";      lseek to the end, read the last 4 bytes: 00 00 + big-endian 16-bit checksum,"]
    c += rng(0x13798, 0x137A8)
    c += [";      seek back 4 bytes, add those 4 bytes to the running sum,"]
    c += rng(0x13810, 0x13838)
    c += [";      subtract them again, fold the running sum of the whole image to 16 bits,"]
    c += rng(0x1383C, 0x1385C)
    c += [";      and compare it with the trailer value (0x000058a5 in the official image):"]
    c += rng(0x13860, 0x13874)
    c += [";      -> fprintf(\"netflash: bad image checksum=0x%04x, expected checksum=0x%04x\"), exit(25)"]
    c += rng(0x138C4, 0x138D0)
    c += [";      equal: return. There is no key, hash or signature anywhere in this check."]
    render(shot_py, os.path.join(out, "1.png"), "text", 1, c,
           [lambda i, l: re.match(r"137(88|8c|90):", l) is not None,
            lambda i, l: re.match(r"138(58|5c|64|c4):", l) is not None],
           "/bin/netflash (v2.2.0) 0x13774-0x138d0 - the only integrity check: 16-bit additive sum vs. trailer")

    # ---------- 2: ztp.script 150-166
    L = lines_of(os.path.join(rootfs, "etc", "scripts", "ztp.script"))
    render(shot_py, os.path.join(out, "2.png"), "bash", 150, [x.rstrip() for x in L[149:166]],
           [lambda i, l: l.startswith("if [ \"$vendorspec_2\" ]") or "backup-url loadimage" in l],
           "/etc/scripts/ztp.script:150-166 - DHCP option 43 sub-option 2 (vendorspec_2) -> backup-url loadimage")

    # ---------- 3: backup-url 235-285
    L = lines_of(os.path.join(rootfs, "etc", "scripts", "backup-url"))
    render(shot_py, os.path.join(out, "3.png"), "bash", 235, [x.rstrip().replace("\t", "    ") for x in L[234:285]],
           [lambda i, l: "local nf=iE" in l or l.strip().startswith("elif [[ $nf") or l.strip().startswith("nf=Zk$nf")
            or "secure_download \"$url\" | netflash" in l],
           "/etc/scripts/backup-url:235-285 - loadimage(): curl | netflash -ZkiE -- - (-i ignores the version)")

    # ---------- 4: qemu-user run of the vendor flasher (verbatim excerpt of the lab log)
    keep = re.compile(r"^(# Tripp Lite|netflash:|--- exit|===|##|0K \(|\s+version that|\s+the firmware|1c\(|    \(the MTD)")
    c, skip = [], False
    for l in lines_of(os.path.join(HERE, "emu", "netflash_poc.log")):
        if l.startswith("==="):
            skip = "wrong_" in l
        if not skip and keep.match(l):
            c.append(l.rstrip())
    rules = [("FORGED: 24 bytes", ["(-t)", "exit"]), ("checksum NOT repaired", ["bad image checksum", "exit"]),
             ("-n =", ["(-t)", "exit"]), ("older version = downgrade", ["older version", "exit"]),
             ("-i =", ["(-t)", "exit"]), ("FORGED image", ["not already in flash", "(-t)", "exit"]),
             ("exact vendor command line", ["not already in flash", "programming FLASH", "exit"])]
    hl = set()
    t = 0
    for i, l in enumerate(c):
        if l.startswith("===") or l.startswith("##") or i == len(c) - 1:
            for key, wants in rules:
                if key in c[t]:
                    for k in range(t, i):
                        if any(w in c[k] for w in wants):
                            hl.add(k)
            t = i
    title = "qemu-arm: vendor /bin/netflash v2.2.0 + MTD fake - excerpt of poc/emu/netflash_poc.log"
    render(shot_py, os.path.join(out, "4_emulation.png"), "text", 1, c, [(lambda S: (lambda i, l: i in S))(hl)], title)

    # ---------- 5: full-system boot (Codex run), verbatim excerpts
    c = ["; report_dir/emulation_evidence (Codex full-system run, 2026-12-29 03:27 CST), excerpts:"]
    q = open(os.path.join(ev, "qemu-command.txt")).read().strip()
    c.append("; qemu-command.txt (wrapped):")
    rest = q
    while rest:
        cut = rest[:100]
        k = max(cut.rfind(" "), cut.rfind(","))
        if len(rest) > 100 and k > 40:
            cut = rest[:k + 1]
        c.append("  " + cut)
        rest = rest[len(cut):]
    c.append("; run.json:")
    rj = [squeeze(x) for x in lines_of(os.path.join(ev, "run.json"))]
    c += [x for x in rj if re.search(r'"(firmware|mode|vm_lifecycle|pid1_init|cherokee_80|cherokee_443|eth0_dhcp)"', x)
          or re.search(r"VM 1383445|exit 0 seconds", x)]
    c.append("; netstat.txt (guest, servers on the web ports):")
    c += [squeeze(x) for x in lines_of(os.path.join(ev, "netstat.txt")) if ":80 " in x or ":443 " in x]
    c.append("; http-index.raw (GET http://127.0.0.1:37205/cgi-bin/index.cgi -> guest port 80), first lines:")
    raw = lines_of(os.path.join(ev, "http-index.raw"))
    c += [x.rstrip() for x in raw[:9]]
    c.append("    ...")
    c += [x.strip() for x in raw if "<title>" in x][:1]
    render(shot_py, os.path.join(out, "5_emulation.png"), "text", 1, c,
           [lambda i, l: l.startswith('"pid1_init"') or l.startswith('"cherokee_80"'),
            lambda i, l: "cherokee-worke" in l and ":80 " in l,
            lambda i, l: l.startswith("HTTP/1.1 200 OK") or "<title>" in l],
           "Full-system QEMU boot of the vendor rootfs (vendor /bin/init = PID 1): Cherokee web UI reachable")


if __name__ == "__main__":
    main()
