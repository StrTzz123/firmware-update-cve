#!/usr/bin/env python3
"""Render the report screenshots from the raw evidence files in poc/evidence/.

    python3 -I make_shots.py <report_dir>

Every snippet is taken verbatim from the evidence text (annotated disassembly of rtthread.bin or
the captured Unicorn output); only the layout is changed: addresses get a "0x" prefix, long string
notes are shortened to "...", long output lines are wrapped, and branch targets carry a short
analyst annotation ("= name"). ANSI colour codes in the captured vendor log lines are removed for
readability (they are kept in poc/evidence/emu_fwimg_check.txt).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
EV = Path(__file__).resolve().parent / "evidence"
WIDTH = 118

# analyst annotations for call targets (derived from the vendor's own __FUNCTION__ log strings / disassembly)
CALLEE = {
    0xA015F40C: "vendor md5(data, len, out16)", 0xA025E3AC: "memcmp(computed, hdr+0x14, 16)",
    0xA0006878: "rt_kprintf", 0xA01635FC: "_ut_fwimg_upgrade_check_img_same",
    0xA016336C: "ut_fwimg_read_imginfo: current flash header", 0xA0163C88: "_ut_fwimg_read_img_header_buffer",
    0xA0164FB0: "ut_fwimg_verify_image_file", 0xA01647D4: "header vs current flash",
    0xA0164A70: "ut_fwimg_upgrade(path, mask, 1)", 0xA01621A4: "file exists?", 0xA0162314: "read text file (max 35)",
    0xA0164F38: "image type: 2 = pmg, 1 = raw", 0xA0142D78: "strlen(md5_text)", 0xA015F494: "md5_file(path, digest)",
    0xA015F668: "hex(digest)", 0xA0142EA4: "strcmp(hex, md5_text)", 0xA0004034: "malloc", 0xA0004418: "free",
    0xA016452C: "ut_fwimg_verify_pmg_file", 0xA016495C: "upgrade size for mask",
}


def fmt_disasm(line):
    m = re.match(r"^([0-9a-f]{8})  (\S+)\s+(.*?)(?:\s+; (.*))?\s*$", line)
    addr, mnem, op, note = m.groups()
    text = "0x%s  %-8s %s" % (addr, mnem, op.strip())
    if mnem in ("bl", "b", "blx") and op.startswith("#"):
        t = int(op[1:], 16)
        note = "= " + CALLEE[t] if t in CALLEE else None
    elif note and note.startswith('"') and not re.match(r'^"[\\x20-\\x7e]+\\"?$', note) and not note.startswith('"; '):
        note = None                                    # non-printable "string" = code bytes, not a string
    if note:
        room = WIDTH - len(text) - 3
        if len(note) > room:
            note = note[:room - 3] + "..."
        text += "  ; " + note
    return text


def disasm_lines(name, addr_ranges, gap_text=None):
    """lines of an annotated disassembly listing inside addr_ranges [(start, endinclusive), ...];
    gaps between the ranges collapse into one marker line"""
    out, gap_start, count = [], None, 0
    first, last = addr_ranges[0][0], addr_ranges[-1][1]
    for line in (EV / name).read_text().split("\n"):
        if not re.match(r"^[0-9a-f]{8}  ", line):
            continue
        a = int(line[:8], 16)
        if a < first or a > last:
            continue
        if any(s <= a <= e for s, e in addr_ranges):
            if gap_start is not None:
                extra = (gap_text or {}).get(gap_start, "")
                out.append("; ... %d instruction(s) omitted, 0x%08X .. 0x%08X %s" % (count, gap_start, prev, extra))
                gap_start = None
            out.append(fmt_disasm(line))
            prev = a
        else:
            if gap_start is None:
                gap_start, count = a, 0
            count += 1
            prev = a
    return out


def text_lines(name, keep, stop=None, width=WIDTH):
    """lines containing any of `keep`; stops at the first line containing `stop` (section end)"""
    out = []
    for raw in (EV / name).read_text().split("\n"):
        if stop and stop in raw:
            break
        if not raw.strip() or not any(k in raw for k in keep):
            continue
        raw = re.sub(r"\\e\[[0-9;]*m", "", raw).rstrip()
        indent = "    " if raw.startswith("    ") else ""
        while len(raw) > width:
            cut = raw.rfind(" ", 0, width)
            out.append(raw[:cut])
            raw = indent + "   " + raw[cut + 1:]
        out.append(raw)
    return out


def hl(lines, *needles):
    """line numbers (1-based) of the first line containing each needle"""
    res = []
    for n in needles:
        hit = [i + 1 for i, l in enumerate(lines) if n in l]
        assert hit, "not found: %r" % n
        res.append(hit[0])
    return res


def render(out_dir, shots, name, title, lines, hl_lines):
    spec = {"output": str((out_dir / "image" / name).resolve()), "lang": "text", "start_line": 1,
            "hl_lines": hl_lines, "title": title, "code": "\n".join(lines) + "\n"}
    sp = shots / (name.replace(".png", ".json"))
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, "-I", SHOT, str(sp)], capture_output=True, text=True)
    print(name, "lines=%d" % len(lines), "maxlen=%d" % max(len(l) for l in lines), "rc=%d" % r.returncode,
          (r.stdout.strip().split("\n") or [""])[-1][:120], r.stderr.strip()[-200:])
    html = Path(spec["output"] + ".html")
    if html.exists():
        html.unlink()


def main():
    out_dir = Path(sys.argv[1]).resolve()
    shots = Path(__file__).resolve().parent / "shots"
    shots.mkdir(exist_ok=True)
    (out_dir / "image").mkdir(exist_ok=True)

    # 1: ut_fwimg_upgrade_check_buffer - the pmg branch
    lines = ["; rtthread.bin (flat image @0xA0000000): ut_fwimg_upgrade_check_buffer() 0xA0164840-0xA01648DC (entry 0xA0164830)",
             "; poc/disasm.py <rtthread.bin> 0xA0164830 0xA0164940;  file offset 0x164830;  r4 = uploaded image, r6 = int *flag"]
    lines += disasm_lines("disasm_ut_fwimg_upgrade_check_buffer.txt", [(0xA0164840, 0xA01648DC)])
    h = hl(lines, "0xa0164864", "0xa01648a4", "0xa01648a8", "0xa01648b8", "0xa01648c8", "0xa01648d4", "0xa01648e0")
    render(out_dir, shots, "1.png", "rtthread.bin: ut_fwimg_upgrade_check_buffer() @0xA0164830 - pmg branch: MD5 over "
           "buffer+hdr[+4] for hdr[+8] bytes, compared with the 16 digest bytes stored in the header itself (hdr+0x14)", lines, h)

    # 2: SD-card path in apl_sd_upgrade
    lines = ["; rtthread.bin: apl_sd_upgrade() - SD-card upgrade;  poc/disasm.py <rtthread.bin> 0xA010A7CC 0xA010A944"]
    lines += disasm_lines("disasm_apl_sd_upgrade.txt", [(0xA010A820, 0xA010A840), (0xA010A8A8, 0xA010A92C)],
                          {0xA010A844: '(reads /sd/upgrade/opt; content "anyway" = force upgrade)'})
    h = hl(lines, "Flash.md5", "0xa0162314", "=00001011", "uboot_en", "#0x440", "0xa0164fb0", "0xa01647d4", "0xa0164a70")
    render(out_dir, shots, "2.png", "rtthread.bin: apl_sd_upgrade() @0xA010A820-0xA010A92C - expected MD5 read from the SD card, "
           "default mask 0x1011, |0x440 (uboot, bootstrap) when /sd/upgrade/uboot_en exists, then flash write", lines, h)

    # 3: ut_fwimg_verify_image_file - MD5 vs Flash.md5 text, empty text accepted
    lines = ["; rtthread.bin: ut_fwimg_verify_image_file(path, md5_text) 0xA0164FB0 (name = its own __FUNCTION__ log string);",
             "; poc/disasm.py <rtthread.bin> 0xA0164F38 0xA0165064;  r0 = path, r1 = text read from /sd/upgrade/Flash.md5"]
    lines += disasm_lines("disasm_ut_fwimg_verify_image_file.txt", [(0xA0164FB0, 0xA0165028), (0xA016503C, 0xA0165058)])
    h = hl(lines, "0xa0164fc8", "0xa0164fdc", "0xa0164fe0", "0xa0164fec", "0xa0164ff8", "0xa0165018", "0xa0165044")
    render(out_dir, shots, "3.png", "rtthread.bin: ut_fwimg_verify_image_file() @0xA0164FB0 - raw image: MD5(file) as hex is "
           "compared with the Flash.md5 text; an EMPTY text skips the comparison and returns 1", lines, h)

    # 4: emulation, network path
    lines = ["$ python3 -I poc/emu_fwimg_check.py <rtthread.bin> <Flash_NHD-876_...img>      (Unicorn 2.x, ARM, iotverify env)",
             "; vendor log lines captured from rt_kprintf (colour codes removed); full output: poc/evidence/emu_fwimg_check.txt"]
    lines += text_lines("emu_fwimg_check.txt", ["== network path", "image: ", "[vendor md5", "Verify pmg", "crc src",
                                                "upgrade flag:", "=> returned", "Invalid upgrade image data"],
                      stop="== SD-card path")
    h = hl(lines, "image: forged pmg", "[vendor md5()]", "Verify pmg format image file md5 ok", "kernel crc src", "=> returned 0",
           "image: same container", "Invalid upgrade image data", "=> returned -1")
    render(out_dir, shots, "4_emulation.png", "Unicorn: vendor ut_fwimg_upgrade_check_buffer() on a forged pmg container "
           "(accepted) and on the same container with one payload byte flipped (rejected)", lines, h)

    # 5: emulation, SD-card path
    lines = ["$ python3 -I poc/emu_fwimg_check.py <rtthread.bin> <Flash_NHD-876_...img>      (Unicorn 2.x, ARM, iotverify env)",
             "; /sd/upgrade/Flash.img and Flash.md5 are served to the vendor's fopen/fread; full output: poc/evidence/emu_fwimg_check.txt"]
    lines += text_lines("emu_fwimg_check.txt", ["== SD-card path", "SD card: ", "=> forged", "=> control", "verify md5 fail",
                                                "summary ("])
    h = hl(lines, "verify_image_file() returned 0", "verify_image_file() returned 1", "verify_image_file() returned -1",
           "control: STOCK image", "summary (")
    render(out_dir, shots, "5_emulation.png", "Unicorn: vendor ut_fwimg_verify_image_file() / ut_fwimg_check_image_file() on an "
           "SD-card Flash.img - forged image accepted with the attacker's digest and with no Flash.md5", lines, h)


if __name__ == "__main__":
    main()
