#!/usr/bin/env python3
"""Render the report screenshots from the evidence files with tools/shot/shot.py.

usage: make_shots.py <report_dir>          (reads <report_dir>/poc/evidence, writes <report_dir>/image/*.png)

Nothing is typed by hand: every instruction line is looked up by address in poc/evidence/bootrom_disasm.txt
(capstone output of verify_static.py) and every output line is copied from the run logs; lines starting with
"; " are the author's section comments. The spec passed to shot.py is kept as poc/evidence/spec_<n>.json.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"
LINE = re.compile(r"^(0x[0-9a-f]+): ([0-9a-f]{8})\s+(\S+)\s*(.*)$")


def main():
    rd = Path(sys.argv[1]).resolve()
    ev, img = rd / "poc" / "evidence", rd / "image"
    img.mkdir(exist_ok=True)
    ins = {}
    for line in (ev / "bootrom_disasm.txt").read_text().splitlines():
        m = LINE.match(line)
        if m:
            addr, raw, mnem, rest = m.groups()
            ops, sep, note = rest.strip().partition("  ; ")
            if len(ops) + len(mnem) + 2 > 30 and len(note) > 40:       # keep the line inside the image width
                ops = re.sub(r"(\$[a-z0-9]+), (\$[a-z0-9]+), (-?0x[0-9a-f]+)", r"\1,\2,\3", ops)
            ins[int(addr, 16)] = f"{addr}  {raw}  {mnem:<7s}{ops.strip()}" + (f"  ; {note}" if sep else "")

    def L(a):
        if a not in ins:
            raise SystemExit(f"address {a:#x} missing from bootrom_disasm.txt")
        return ins[a]

    def listing(parts):
        out, hl = [], []
        for p in parts:
            if isinstance(p, str):                       # comment line
                out.append("; " + p)
            elif isinstance(p, tuple):                   # (address, highlight)
                out.append(L(p[0]))
                hl.append(len(out))
            else:
                out.append(L(p))
        return "\n".join(out), hl

    specs = []

    # 1 ----------------------------------------------------------- load_image(): the whole verification chain
    code, hl = listing([
        "BDCOM 3310B (BD_3314) Boot ROM application bootstrap.bin, link base 0x84000000 (capstone listing)",
        "load_image(name, info) @ 0x8400AB60 - reads the image, checks it, decompresses it, jumps into it",
        "-- header (0x2040 bytes): magic and the 'checksum method' flag --",
        0x8400AC84, 0x8400AC88, (0x8400AC8C,), 0x8400AC90, 0x8400AC94, 0x8400AC98, 0x8400AC9C, 0x8400ACA0,
        0x8400ACBC, (0x8400ACCC,), 0x8400ACD0, (0x8400ACD8,), 0x8400ACE0, 0x8400ACE4, 0x8400ACE8,
        0x8400ACF4, (0x8400ACFC,),
        "-- per-block loop (510 blocks): CRC-32 of the block, low 16 bits vs table entry, running CRC --",
        0x8400AE54, (0x8400AE6C,), (0x8400AE7C,), 0x8400AE80, 0x8400AE84, (0x8400AE88,), 0x8400B130, 0x8400B134, 0x8400B138,
        (0x8400AE9C,), 0x8400AEA4, 0x8400AEF4,
        "-- after the last block: running CRC vs header 0x24, then hand-off to the image --",
        0x8400AFA4, (0x8400AFB0,), 0x8400AFB8, 0x8400AFBC, 0x8400AFC0, 0x8400B10C, (0x8400B168,),
    ])
    specs.append(("1.png", code, hl, "bootstrap.bin @0x84000000: load_image() 0x8400AB60 - magic + CRC-32 only, then jalr into the image"))

    # 2 ----------------------------------------------------------- crc32(): key-less table CRC + static table facts
    code, hl = listing([
        "crc32(buf, crc, len) @ 0x8402CE30 - the only digest load_image() uses: crc = TBL[(crc ^ b) & 0xFF] ^ (crc >> 8)",
    ] + [(a,) if a in (0x8402CE5C, 0x8402CE64, 0x8402CE70) else a for a in range(0x8402CE30, 0x8402CE7C, 4)])
    tail = [l.strip() for l in (ev / "static_verify.txt").read_text().splitlines() if l.strip().startswith(("0x840ECBA0:", "0x840ECFA0:"))]
    code += "\n; -- poc/evidence/static_verify.txt [3] --\n" + "\n".join("; " + t.replace("    ", " ") for t in tail)
    specs.append(("2.png", code, hl, "bootstrap.bin: crc32() 0x8402CE30 - standard CRC-32 (poly 0xEDB88320), no key, no final xor"))

    # 3 ----------------------------------------------------------- rom_update_check(): y/n override + its caller
    code, hl = listing([
        "rom_update_check(buf, len) @ 0x8401F4E0 - switch type of the uploaded rom.bin (u16 at nested header +0x3E)",
        "against the device value from 0x8402ACA0",
        0x8401F548, (0x8401F550,), 0x8401F554, (0x8401F558,), 0x8401F560, 0x8401F564, (0x8401F568,),
        "-- mismatch: print both values, ask, and continue on 'y' / 'Y' --",
        0x8401F578, 0x8401F57C, 0x8401F588, 0x8401F594, (0x8401F598,), 0x8401F59C, 0x8401F5A4, 0x8401F5AC,
        "-- answers: 0x79 = y or 0x59 = Y skip to the continue label; anything else returns -2 / -3 --",
        0x8401F5E4, 0x8401F5E8, (0x8401F5EC,), 0x8401F5F4, 0x8401F5F8, (0x8401F5FC,), 0x8401F604,
        "-- sole caller (bootrom update flow): rc 0 -> 'Please wait for update Bootrom...' -> flash write --",
        0x84021910, 0x84021914, 0x84021918, (0x84021920,), 0x84021930, 0x84021934, 0x84021938, 0x84021940,
    ])
    specs.append(("3.png", code, hl, "bootstrap.bin: rom_update_check() 0x8401F4E0 - type/hardware mismatch is only a (y/n) prompt; caller 0x84021910"))

    # 4 ----------------------------------------------------------- Unicorn run of load_image()
    keep = re.compile(r"^(bootstrap\.bin |vendor code under test|=== |events|console error|memory @|  expected sha256|"
                      r"  bytes at patch|console \(tail\)|VERDICT)")
    lines = []
    for l in (ev / "emu_loader.log").read_text().splitlines():
        if l.startswith("bootstrap.bin "):                    # 64-hex digest shortened to 16 + "..."
            l = "; " + re.sub(r"sha256=([0-9a-f]{16})[0-9a-f]{48}", r"sha256=\1...", l.rstrip())
        elif l.startswith("  expected sha256"):                       # too long for one line: label / value
            l = re.sub(r"  expected sha256 \(decompressed image\): ([0-9a-f]{64})  (-> equal: \w+)",
                       r"  expected sha256 (decompressed image):\n  \1  \2", l.rstrip())
            lines.extend(l.split("\n"))
            continue
        elif keep.match(l) and "stand-in" not in l:
            lines.append(l.rstrip())
            continue
        else:
            continue
        lines.append(l)
    code = "; Unicorn 2.1.4 (MIPS32 BE), poc/emu_loader.py - vendor load_image() 0x8400AB60 run on 4 images\n" + \
           "; (verbatim poc/evidence/emu_loader.log; open/read/malloc/printf are environment stand-ins)\n" + "\n".join(lines)
    hl = [i + 1 for i, l in enumerate(code.split("\n")) if l.startswith("VERDICT") or l.startswith("console error")]
    specs.append(("4_emulation.png", code, hl, "Unicorn: vendor Boot ROM load_image() on vendor vs. tampered images (emu_loader.log)"))

    # 5 ----------------------------------------------------------- Unicorn run of rom_update_check() + full-system QEMU record
    tc = [l.rstrip() for l in (ev / "emu_typecheck.log").read_text().splitlines()
          if l.startswith(("--- ", "device:", "  console: Switch", "  console: Hardware", "  rc ="))]
    fs = ["; Level 1 full-system QEMU (earlier harness run, emulation_evidence/, 2026-12-29 05:04-05:19 +08:00):"]
    fs += ["; " + l.rstrip() for l in (rd / "emulation_evidence" / "rom_sys" / "console.log").read_text().splitlines() if l.strip()]
    fs += ["; - emu_boot_probe.py result (emulation_evidence/boot.log):"]
    fs += ["; " + l.rstrip() for l in (rd / "emulation_evidence" / "boot.log").read_text().splitlines() if '"arch"' in l or '"outcome"' in l]
    code = ("; Unicorn 2.1.4, poc/emu_typecheck.py - vendor rom_update_check() 0x8401F4E0 (verbatim emu_typecheck.log)\n"
            "; stand-ins: device switch type 0x8402ACA0, device hw version 0x8402ACD0, console line reader 0x840979DC\n"
            + "\n".join(tc) + "\n" + "\n".join(fs))
    all_lines = code.split("\n")
    hl = [i + 1 for i, l in enumerate(all_lines) if l.strip().startswith("rc =") or "Cannot find a boot image" in l
          or '"outcome"' in l]
    specs.append(("5_emulation.png", code, hl, "Unicorn: rom_update_check() answers (emu_typecheck.log) + full-system QEMU cold boot (emulation_evidence)"))

    for name, code, hl, title in specs:
        assert max(len(l) for l in code.split("\n")) <= 118, (name, max(len(l) for l in code.split("\n")))
        spec = {"output": str(img / name), "lang": "text", "start_line": 1, "hl_lines": hl, "title": title, "code": code}
        sp = ev / f"spec_{name.replace('.png', '')}.json"
        sp.write_text(json.dumps(spec, indent=1) + "\n")
        r = subprocess.run([sys.executable, "-I", str(SHOT), str(sp)], capture_output=True, text=True)
        out = [l for l in (r.stdout + r.stderr).splitlines() if "WROTE" in l or "rror" in l]
        print(name, f"{len(code.splitlines())} lines, hl={hl}", "|", " ".join(out)[:200])
        (img / name.replace(".png", ".html")).unlink(missing_ok=True)


if __name__ == "__main__":
    main()
