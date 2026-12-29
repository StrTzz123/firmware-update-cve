#!/usr/bin/env python3
"""Write the shot.py specs (image/1..5) for the report from the real evidence files.

Usage: python3 -I make_shots.py <report_dir> <work_dir>      (work_dir/unpack/app.bin = unpack.py output)
Then render:  for f in <work_dir>/shots/*.json; do python3 -I tools/shot/shot.py "$f"; done
Every code block is taken verbatim from app.bin (capstone) or from the log files in poc/evidence/ and
emulation_evidence/; long lines are only re-wrapped at spaces (indent 6) for the 110-column frame.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))      # -I: add the script's own directory
from disasm_annot import annotated                            # noqa: E402
from mips import Image                                        # noqa: E402

WIDTH = 112


def wrap(line, indent="      "):
    out, cur = [], line
    while len(cur) > WIDTH:
        cut = cur.rfind(" ", 0, WIDTH)
        if cut < 0:
            break
        out.append(cur[:cut])
        cur = indent + cur[cut + 1:]
    out.append(cur)
    return out


def block(lines):
    """lines: str (verbatim, wrapped) or ('hl', str) (highlight it) or ('at', addr, text) (highlight by VA)."""
    code, hl = [], []
    for item in lines:
        if isinstance(item, tuple) and item[0] == "hl":
            for w in wrap(item[1]):
                code.append(w)
                hl.append(len(code))
        elif isinstance(item, tuple) and item[0] == "at":
            _, addr, text = item
            pieces = wrap(text)
            for k, w in enumerate(pieces):
                code.append(w)
                if k == 0 and int(w.split()[0], 16) == addr:      # first piece starts with the VA
                    hl.extend(range(len(code), len(code) + len(pieces)))
        else:
            code.extend(wrap(item))
    return "\n".join(code) + "\n", hl


def disasm(im, lo, hi, marks):
    return [("at", a, t) if a in marks else t for a, t in ((int(l.split()[0], 16), l) for l in annotated(im, lo, hi))]


def picked(path, patterns):
    out = []
    for line in Path(path).read_text().splitlines():
        if any(re.search(p, line) for p in patterns):
            out.extend(wrap(line.rstrip()))
    return out


def main():
    R, W = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    im = Image(W / "unpack" / "app.bin")
    ev, ee, out = R / "poc" / "evidence", R / "emulation_evidence", W / "shots"
    out.mkdir(parents=True, exist_ok=True)
    specs = []

    # 1 -- firmup_check: the only integrity checks (CRC32 trailer + magic)
    code, hl = block([
        "; app.bin (Nucleus PLUS application image, MIPS32 big-endian; VA = 0x80000000 + file offset)",
        "; firmup_check() 0x80290540 - called by the CLI `firmware-update execute` handlers (0x800f3624, 0x800f3a20, 0x800f3bb4)",
        "; buf = [0x809e2c4c] (downloaded file), len = [0x80e234d8] - buf; no signature, MAC or key is involved",
        *disasm(im, 0x802906D8, 0x802907F4, {0x802906E4, 0x802906F0, 0x80290700, 0x80290718, 0x80290728,
                                             0x80290738, 0x80290748, 0x80290758, 0x802907E4, 0x802907EC}),
    ])
    specs.append(("1.png", code, hl, "app.bin 0x2906d8-0x2907f0 (VA 0x802906d8): firmup_check - XOR decode, CRC32 trailer, \"QT08\" magic"))

    # 2 -- xor_decode with the embedded key
    code, hl = block([
        "; xor_decode() 0x8056c0b0 - in-place XOR of the image with a 512-byte key; callers: 0x802906e4 (CLI/HTTP),",
        "; 0x803037b8 (L2MS import), 0x803f562c (TFTP), 0x80544f4c (Web upload)",
        "; t2 = 0x809c9810 = app.bin+0x9c9810: key table, verified byte-identical to swx2210-8g.bin[0x200:0x400]",
        "; (that block is all-zero plaintext, so every vendor file carries the key in clear)",
        *disasm(im, 0x8056C0B0, 0x8056C10C, {0x8056C0B8, 0x8056C0E4, 0x8056C0EC}),
    ])
    specs.append(("2.png", code, hl, "app.bin 0x56c0b0 (VA 0x8056c0b0): xor_decode - 512-byte key hardcoded at 0x809c9810"))

    # 3 -- firmup_exec writes the buffer; default URL
    code, hl = block([
        "; firmup_exec() 0x80291124 - runs after \"Update to this firmware? (Y/N)\" was answered with Y",
        "; (requires [0x809e2c44] == 1: new revision); same buffer that passed CRC32 + magic, nothing is re-checked",
        *disasm(im, 0x802911C0, 0x8029125C, {0x802911F4, 0x80291208, 0x80291210, 0x80291254}),
        "; firmware-update settings initialiser 0x805049c0: default download URL = literal at app.bin+0x63bfa4",
        *disasm(im, 0x805049E4, 0x80504A00, {0x805049F4, 0x805049F8}),
    ])
    specs.append(("3.png", code, hl, "app.bin: firmup_exec rom_write + reset (VA 0x802911ec) and the hardcoded http:// update URL (0x805049e8)"))

    # 4 -- emulation: forged image accepted and handed to the flash routine
    code, hl = block([("hl", l) if re.search(r"crc32 computed|Found the new|answers Y|call_rom_write|rom_write: a0|TAMPERED|VERDICT", l)
                      else l for l in picked(ev / "emu_forged.log", ["."])])
    specs.append(("4_emulation.png", code, hl,
                  "poc/evidence/emu_forged.log - vendor firmup_check/firmup_exec under Unicorn (MIPS32 BE): forged.bin accepted"))

    # 5 -- emulation controls + the full-system attempt record
    lines = ["; Controls - same vendor code, other inputs (poc/evidence/emu_*.log)"]
    for label, pats in (("vendor_same_rev", [r"^running image", r"crc32 computed", r"latest revision", r"VERDICT"]),
                        ("vendor_as_new", [r"^running image", r"crc32 computed", r"Found the new", r"rom_write: a0", r"VERDICT"]),
                        ("stale_crc", [r"^running image", r"crc32 computed", r"Check CRC fail", r"VERDICT"]),
                        ("downgrade_denied", [r"^running image", r"Found the old", r"revision-down", r"VERDICT"]),
                        ("downgrade_allowed", [r"^running image", r"revision-down", r"Update to this", r"VERDICT"]),
                        ("plain_cli", [r"^running image", r"crc32 computed", r"VERDICT"]),
                        ("stale_crc_state1", [r"^running image", r"crc32 computed", r"Found the new", r"VERDICT"])):
        lines.append(f"=== emu_{label}.log")
        lines += picked(ev / f"emu_{label}.log", pats)
    lines.append("; Full-system attempt (emulation_evidence/, Codex run): emu_boot_probe.py with the binwalk output as --rootfs")
    lines += ["    " + l for l in Path(ee / "boot.json").read_text().splitlines()[1:10]]
    lines.append("=== console.log: raw swx2210-8g.bin as -initrd of the Debian 6.1.0-50-armmp kernel")
    lines += [l for l in Path(ee / "console.log").read_text().replace("\r", "").splitlines()
              if "Initramfs unpacking failed" in l or "Kernel panic" in l]
    code, hl = block([("hl", l) if re.search(r"MISMATCH|Check CRC fail|Do not allow to revision-down|VERDICT: WRITTEN"
                                             r"|UnsupportedArch|Kernel panic", l)
                      else l for l in lines])
    specs.append(("5_emulation.png", code, hl,
                  "Emulation controls (vendor file, stale CRC, downgrade, plain file) and the full-system QEMU attempt record"))
    for name, code, hl, title in specs:
        (out / (name + ".json")).write_text(json.dumps({"output": str(R / "image" / name), "lang": "text", "start_line": 1,
                                                         "hl_lines": hl, "title": title, "code": code}, indent=1))
        print(f"{name}: {len(code.splitlines())} lines, longest {max(len(l) for l in code.splitlines())}, highlights {len(hl)}")


if __name__ == "__main__":
    main()
