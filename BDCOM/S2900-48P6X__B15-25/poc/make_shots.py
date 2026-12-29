#!/usr/bin/env python3
"""Render image/1.png .. image/5.png with tools/shot/shot.py from the real evidence files.

  image/1.png            vendor image validator check_image() 0x80266044 (check_disasm.txt)
  image/2.png            crc32() 0x80260810 and the file-syn magic-only check (check_disasm.txt)
  image/3_emulation.png  Unicorn run of the vendor validator (evidence/emu_run.log)
  image/4_emulation.png  full-system QEMU attempt, Codex record (emulation_evidence/*)
  image/5.png            container / integrity values cross-check (evidence/static_verify.txt)

Usage: make_shots.py <report_dir> <shot.py>
"""
import subprocess
import sys
from pathlib import Path

root, shot = Path(sys.argv[1]), Path(sys.argv[2])
ev, codex, img = root / "poc" / "evidence", root / "emulation_evidence", root / "image"
img.mkdir(exist_ok=True)

# full-system record: verbatim copies of the Codex evidence files with a label line each
full = []


def add(label, text):
    full.append(f"## {label}")
    full.extend(l.rstrip("\r") for l in text.split("\n"))
    full.append("")


add("emu_boot_probe.py --rootfs _work/unpacked --probe \"GET /\"  (emulation_evidence/boot.log, exit 1)",
    (codex / "boot.log").read_text())
import textwrap
qemu_cmd = (codex / "clock_long.run").read_text().split("\n")[0]
add("qemu-system-mips full-system boot of the extracted VxWorks image (emulation_evidence/clock_long.run, line 1, folded at 150 chars)",
    "\n".join(textwrap.wrap(qemu_cmd, width=150, subsequent_indent=" " * 9)))
add("serial console of that VM (emulation_evidence/console.log, CR removed)",
    (codex / "console.log").read_text())
add("runs: name pid qemu_exit captured_serial_bytes trace_bytes (emulation_evidence/vms.txt)",
    (codex / "vms.txt").read_text())
add("HTTP probes against 127.0.0.1:36761 -> 10.0.2.15:80 (emulation_evidence/probes.exit)",
    (codex / "probes.exit").read_text())
(ev / "fullsystem_codex_evidence.txt").write_text("\n".join(full))


def render(name, title, lines, hl_pred, lang="text"):
    code = "\n".join(lines)
    hl = [i + 1 for i, l in enumerate(lines) if any(p(l) for p in hl_pred)]
    assert hl, name
    spec = {"output": str(img / name), "lang": lang, "start_line": 1, "title": title,
            "hl_lines": hl, "code": code}
    (ev / f"spec_{name}.json").write_text(__import__("json").dumps(spec, indent=1))
    subprocess.run([sys.executable, "-I", str(shot), str(ev / f"spec_{name}.json")], check=True)
    print(name, "lines", len(lines), "highlighted", hl)


dis = (ev / "check_disasm.txt").read_text().split("\n")
by_va = {l.split("  ")[0]: l for l in dis if l.startswith("0x")}


def va_range(lo, hi):
    out, a = [], lo
    while a <= hi:
        out.append(by_va[f"{a:#010x}"])
        a += 4
    return out


# 1: validator - magic / version check, then CRC TLV handling + crc32 call + compare + return
part1 = va_range(0x802660B0, 0x802660FC)          # memcpy header, magic, version
part2 = va_range(0x802661BC, 0x8026627C)          # TLV key == 0xC ... crc32 ... beq ... return
lines = ["; flash offset = VA - 0x80010000; image BD_3954_interAptiv_2.2.0F_103119.bin, 57 RAR chunks -> VxWorks MIPS32 BE",
         "; ---- check_image(buf, len) @ 0x80266044: header copy, 'BDCO' magic, format version ----"] + part1 + \
        ["        ..."] + ["; ---- TLV walk: record key 0xC carries the stored CRC32; crc32() over buf[0 .. len-0xC] ----"] + part2
render("1.png", "firmware.bin:0x256044 (VA 0x80266044) check_image(): BDCO magic + version!=0 + key-less CRC32 are the only checks",
       lines, [lambda l: l.startswith(("0x802660c8", "0x802660d0", "0x802660e4", "0x802660ec")),
               lambda l: l.startswith(("0x802661bc", "0x802661c4", "0x80266224", "0x8026623c", "0x80266250", "0x80266258", "0x80266264"))])

# 2: crc32 routine + file-syn magic-only check
crc = va_range(0x80260810, 0x8026089C)
fs = va_range(0x803867D8, 0x8038685C)
lines = ["; ---- crc32(buf, len) @ 0x80260810: init 0xFFFFFFFF, table 0x81665E70, returned without final xor (no key) ----"] + crc + \
        ["        ...",
         "; ---- 'update' module header reader 0x80386730 (update switch <file> / stack push): first 0x2040 bytes, magic only ----"] + fs
render("2.png", "firmware.bin:0x250810 crc32() (standard poly 0xEDB88320) and firmware.bin:0x3767d8 'update' module header reader: magic-only check",
       lines, [lambda l: l.startswith(("0x80260824", "0x80260868", "0x8026087c", "0x80260890")),
               lambda l: l.startswith(("0x803867e0", "0x803867ec", "0x803867f0", "0x803867f4", "0x8038685c"))])

# 3: Unicorn run (the command line echoed by reproduce.sh is folded at 120 characters)
log = []
for l in (ev / "emu_run.log").read_text().rstrip("\n").split("\n"):
    log += textwrap.wrap(l, width=120, subsequent_indent=" " * 24, break_long_words=False) if l.startswith("$ ") and len(l) > 120 else [l]
render("3_emulation.png", "poc/evidence/emu_run.log - vendor check_image() 0x80266044 + crc32() 0x80260810 executed under Unicorn (MIPS32 BE)",
       log, [lambda l: l.endswith("rc=  0 accepted") or "CRC32 mismatch" in l or l.startswith("flash image")])

# 4: full-system record
render("4_emulation.png", "emulation_evidence/ - full-system QEMU attempt (qemu-system-mips -M malta) and IotAgentQemu harness result",
       full, [lambda l: "UnsupportedArch" in l or "System startup OK" in l or "product_info_init error" in l
              or "bootrom_init failed" in l or l.startswith("curl_exit")])

# 5: static cross-check (TLV tail, both integrity values, shipped configuration)
sv = (ev / "static_verify.txt").read_text().split("\n")
s, e = next(i for i, l in enumerate(sv) if l.startswith("[2]")), next(i for i, l in enumerate(sv) if l.startswith("[5]"))
lines = [l if len(l) < 200 else l[:200] for l in sv[s:e] if l.strip() and "littleVer" not in l]
render("5.png", "poc/evidence/static_verify.txt [2]-[4] - container TLV tail: stored CRC32 / SHA-256 field are plain digests; data inside the image",
       lines, [lambda l: "MATCH" in l or "username admin" in l or "SHA-256 field @" in l])
