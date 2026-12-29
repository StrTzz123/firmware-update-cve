#!/usr/bin/env python3
"""Render the B10-10 report screenshots with tools/shot/shot.py from real, already-captured evidence.

usage: make_shots.py <report_dir> <shot.py>
Sources: report_dir/emulation_evidence/poc-run/* (serial console of the PoC run), disassembly excerpts and
the static-evidence transcript produced on the server from the extracted firmware. Nothing is typed by hand.
"""
import json, re, subprocess, sys
from pathlib import Path

rd = Path(sys.argv[1]).resolve()
shot = Path(sys.argv[2]).resolve()
ev = rd / "emulation_evidence" / "poc-run"
lab = Path(__file__).resolve().parent
src = lab / "shot_src"
specs = lab / "shot_specs"
img = rd / "image"
specs.mkdir(exist_ok=True)
img.mkdir(exist_ok=True)


def lines_with(text, *needles, all_lines=False):
    out = []
    for i, l in enumerate(text.split("\n"), 1):
        if any(n in l for n in needles):
            out.append(i)
    # merge consecutive line numbers into ranges
    rng, start, prev = [], None, None
    for n in out:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            rng.append([start, prev] if start != prev else start)
            start = prev = n
    if start is not None:
        rng.append([start, prev] if start != prev else start)
    return rng


def fold(text, width=112):
    out = []
    for l in text.split("\n"):
        while len(l) > width:
            cut = l.rfind(" ", 0, width)
            if cut < 40:
                break
            out.append(l[:cut])
            l = "    " + l[cut + 1:]
        out.append(l)
    return "\n".join(out)


def render(name, code, lang, title, hl, start_line=1):
    out = img / name
    spec = specs / (name.replace(".png", ".json"))
    spec.write_text(json.dumps({"output": str(out), "lang": lang, "start_line": start_line,
                                "hl_lines": hl, "title": title, "code": code}, indent=1))
    r = subprocess.run([sys.executable, "-I", str(shot), str(spec)], capture_output=True, text=True)
    print(name, r.returncode, (r.stdout + r.stderr).strip()[-160:])
    html = out.with_suffix(".html")
    if html.exists():
        html.unlink()
    width = max(len(l) for l in code.split("\n"))
    print("   lines=%d maxwidth=%d hl=%s" % (len(code.rstrip("\n").split("\n")), width, hl))


# 1. check_squashfs_crc (vendor library, Dagger ARM build) ------------------------------
t = (src / "check_squashfs_crc.txt").read_text().rstrip("\n").split("\n")
code = "\n".join(t[:46])
render("1.png", code, "text",
       "lib/libmtdhelper.so.0 (WeOS 5.8.2 Dagger) check_squashfs_crc @0x4d18-0x4dd0, llvm-objdump -d (Thumb)",
       lines_with(code, "add\tr1, r0, #40", "mov\tr2, #8", "add\tr0, sp, #48", "bl\t0x14e8",
                  "ldr\tr5, [sp, #0x30]", "add\tr2, sp, #60", "mov\tr0, r4", "ldr\tr6, [pc", "mov\tr1, r5",
                  "bl\t0x1428", "sub\tr2, r5, #1", "add\tr2, r4, r2", "add\tr3, sp, #59", "add\tr12, sp, #79",
                  "add\tr6, pc, r6", "ldrb\tr0, [r3, #0x1]!", "ldrb\tr1, [r2, #0x1]!", "cmp\tr0, r1",
                  "bne\t0x4dd4", "cmp\tr12, r3", "bne\t0x4d60", "mov\tr0, #0", "add\tsp, sp, #84", "pop\t{r4, r5",
                  "bx\tlr") + lines_with(code, "ldr\tr1, [pc, #0x1f8]", "add\tr1, pc, r1", "bl\t0x16e0 <syslog@plt>     @ imm = #-0x36e8"))

# 2. static evidence transcript ------------------------------------------------------------
code = (src / "static_strings.txt").read_text().rstrip("\n")
render("2.png", code, "text",
       "Real server commands on the extracted WeOS 5.8.2 Dagger rootfs ($D) and on WeOS-5.8.2.pkg",
       lines_with(code, "-n, --no-checks", "dpkg -i %s", "pkg-filter >/upgrade/download", "Failed FTP download",
                  " 1ceb0 -n", " 1ced8 Boot Loader", "Cannot bypass signature check", "task [39] /bin/upgrade",
                  "bypass the image signature check", "Image signature will not be verified",
                  "family=Dagger product=Standard", "lib/libmtdhelper.so.0", "exec upgrade -P $nofail",
                  "228 ELF files scanned"))

# 3. mtd_verify_image: deb accepted after magic only, and the --no-checks return ------------
code = (src / "mtd_verify_image_deb.txt").read_text().rstrip("\n")
render("3.png", code, "text",
       "lib/libmtdhelper.so.0 mtd_verify_image @0x3640-0x36cc: deb branch and the no-checks return",
       lines_with(code, "bl\t0x1758 <mtd_image_is_deb@plt>", "cmp\tr0, #0", "movne\tr5, #5", "bne\t0x3688",
                  "bl\t0x16bc <mtd_munmap@plt>", "cmp\tr7, #0", "strne\tr5, [r7]", "cmp\tr8, #0", "beq\t0x35ac",
                  "ldr\tr1, [pc, #0x69c]", "mov\tr0, #6", "add\tr1, pc, r1", "bl\t0x16e0 <syslog@plt>     @ imm = #-0x1fec",
                  "mov\tr0, #0", "b\t0x33d8"))

# 4./5. PoC run serial console ---------------------------------------------------------------
con = (ev / "console-readable.txt").read_text(errors="replace").split("\n")
clean = [l for l in con if not re.search(r"% \||^\d+%$", l)]
text = "\n".join(clean)
hdr = ("# QEMU serial console, vendor WeOS 5.8.2 (Dagger armel) kernel 4.19.58-582 + vendor rootfs, TCG; run poc8,\n"
       "# 2026-12-29 11:23-11:26 CST. PoC stage = observer script started after switch_root; progress bars removed.\n")


def section(begin, end):
    s = next(i for i, l in enumerate(clean) if begin in l)
    clean[s] = clean[s][clean[s].index(begin):]      # drop the getty prompt that shares the line
    e = next(i for i, l in enumerate(clean) if i > s and end in l)
    return "\n".join(clean[s:e]).rstrip()


e1 = fold(section("=== B10-10 PoC [0] environment ===", "=== B10-10 PoC [2]"))
render("4_emulation.png", hdr + e1, "text",
       "PoC [1]: forged image (planted file + recomputed SHA-1 postfix) fetched by /bin/upgrade over TFTP from 10.0.2.2, all checks on",
       lines_with(hdr + e1, "Linux_backup sha256 BEFORE", "vendor image: 34f50c32", "upgrade -b -R Linux_backup 10.0.2.2 forged.bin",
                  "Failed FTP download, trying TFTP", "Type: SquashFS", "ID: OK", "Size: OK", "CRC: OK",
                  "Flashing /dev/mtd3", "rc=0", "AFTER forged image", "34ba0be75b3e6a05", "forged.bin: 34ba0be7",
                  "mount /dev/mtdblock3 rc=", "B10-10 PoC marker", "It was added by the auditor",
                  "flashed /bin/upgrade is byte-identical"))

e2 = fold(section("=== B10-10 PoC [2]", "=== B10-10 PoC [4]"))
render("5_emulation.png", hdr + e2, "text",
       "PoC [2]+[3]: same attacker squashfs with the vendor's old postfix -> rejected (rc=45); with -n (CLI 'force') -> flashed",
       lines_with(hdr + e2, "upgrade -b -R Linux_backup 10.0.2.2 stale.bin", "CRC: Failed", "Failed verifying file CRC!",
                  "rc=45", "AFTER control", "34ba0be75b3e6a05", "unchanged = forged.bin",
                  "upgrade -n -b -R Linux_backup 10.0.2.2 stale.bin", "User requested --no-checks",
                  "Flashing /dev/mtd3", "rc=0", "AFTER --no-checks", "a44888efb1c7d999", "stale.bin: a44888efb1c7d999",
                  "=== B10-10 PoC [2]", "=== B10-10 PoC [3]"))
