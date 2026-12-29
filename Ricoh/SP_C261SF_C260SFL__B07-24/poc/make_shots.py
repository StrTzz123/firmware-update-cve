#!/usr/bin/env python3
"""Render the B07-24 report screenshots with tools/shot/shot.py.

    make_shots.py --report <report_dir> --disasm <poc/disasm.py> --bad <trial3_dir>
                   --forged <trial4_dir> --unicorn <unicorn_out_dir>

Every image is built from real files: capstone listings of the decompressed
application image, the guest console (UART) log of the full-system runs, the
plugin's DMA log, the saved emulated flash and the Unicorn transcripts.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = "/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py"


def disasm(py, script, main_bin, base, spec):
    out = subprocess.run([py, "-I", script, str(main_bin), base, spec], capture_output=True, text=True, check=True).stdout
    return [l for l in out.splitlines() if not l.startswith("----")]


def window(lines, start_re, end_re=None, keep_re=None, limit=44):
    """Lines from the first match of start_re up to (including) the first later match of end_re."""
    i = next(k for k, l in enumerate(lines) if re.search(start_re, l))
    j = i
    if end_re:
        j = next(k for k in range(i + 1, len(lines)) if re.search(end_re, lines[k]))
    sel = lines[i:j + 1]
    if keep_re:
        sel = [l for l in sel if re.search(keep_re, l)]
    return [l.rstrip()[:112] for l in sel][:limit]


def hl(lines, *patterns):
    out = []
    for p in patterns:
        out += [k + 1 for k, l in enumerate(lines) if re.search(p, l)]
    return sorted(set(out))


def render(spec, html_out):
    spec["output"] = str(spec["output"])
    sp = html_out / (Path(spec["output"]).stem + ".json")
    sp.write_text(json.dumps(spec, ensure_ascii=False))
    # the exact text that is rendered is kept with the evidence
    (rep_text / (Path(spec["output"]).stem + ".txt")).write_text(spec["code"] + "\n")
    r = subprocess.run([sys.executable, SHOT, str(sp)], capture_output=True, text=True)
    print(Path(spec["output"]).name, "rc=%d" % r.returncode, (r.stdout + r.stderr).strip().splitlines()[-1:])
    side = Path(spec["output"] + ".html")
    if side.exists():
        side.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", required=True)
    ap.add_argument("--disasm", required=True)
    ap.add_argument("--bad", required=True, help="trial dir with console.log of the rejected stream")
    ap.add_argument("--forged", required=True, help="trial dir with console.log/dma.log/flash_diff.txt of the accepted stream")
    ap.add_argument("--unicorn", required=True)
    a = ap.parse_args()
    rep = Path(a.report)
    global rep_text
    rep_text = rep / "poc" / "evidence" / "shots_text"
    rep_text.mkdir(parents=True, exist_ok=True)
    img = rep / "image"
    img.mkdir(exist_ok=True)
    specs = rep / "_work" / "shot_specs"
    specs.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    main_bin = rep / "_work" / "images" / "main.bin"

    # ---- 1: print-data sniffer
    head = ["; application image decompressed from 1.25.brn (offset 0xA0030, zlib), linked at VA 0",
            "; PDL auto-sense state machine fed by the host print-data path (function 0x30E954,",
            "; called from 0x3106D4).  Global 0x011BF280 holds the 4 bytes  1b 2a 6e 10",
            "; = magic of the .brn firmware header."]
    body = disasm(py, a.disasm, main_bin, "0", "30f23c:a0")
    lines = head + body
    render(dict(output=img / "1_sniffer.png", lang="text", start_line=1,
                hl_lines=hl(lines, r"cmp +r3, r6", r"cmp +r6, sl", r"cmp +r0, r6", r"bl +#0x34c18c"),
                title="main.bin (V1.25 app): PDL sniffer 0x30F23C-0x30F2D4 - magic match calls firmware_Update",
                code="\n".join(lines)), specs)

    # ---- 2: UpdateFirmware / FWprogram
    head = ["; main.bin (V1.25 application image), VA = file offset.  Excerpts of the update path.",
            "; (a) UpdateFirmware 0x48FBE4: r7 = header checksum, sb = additive byte sum of the data,",
            ";     ctx+4 = header type, r8 = header[16] load address, sl = header[20] flash target"]
    a1 = disasm(py, a.disasm, main_bin, "0", "48fc9c:68")
    head2 = ["; (b) FWprogram 0x48FACC: flash offset = target & ~0xF8000000, data, length -> SPI write"]
    a2 = disasm(py, a.disasm, main_bin, "0", "48fb88:28")
    head3 = ["; (c) SPI_WriteFlash_OverLap 0x35EA88 (flash/flashnvram.c): the only range check is the",
             ";     16 MiB flash size (global 0x011BF278 = 0x01000000)"]
    a3 = disasm(py, a.disasm, main_bin, "0", "35ea88:44")
    lines = head + a1 + head2 + a2 + head3 + a3
    render(dict(output=img / "2_update_path.png", lang="text", start_line=1,
                hl_lines=hl(lines, r"cmp +sb, r7", r"mvn +r7, r7", r"mvn +r7, r7", r"checksum ERROR", r"cmp +r3, #0xd0",
                            r"cmp +r3, #0xd1", r"bl +#0x48facc", r"bl +#0x48f720", r"bic +r0, r8, #0xf8000000",
                            r"bl +#0x35ea88"),
                title="main.bin: UpdateFirmware 0x48FC9C / FWprogram 0x48FB88 - additive sum, attacker header fields drive the write",
                code="\n".join(lines)), specs)

    # ---- 3: full-system, wrong checksum rejected
    con = Path(a.bad, "console.log").read_text(errors="replace").splitlines()
    head = ["; full-system QEMU (qemu-system-arm -M none -cpu arm1176 + TCG peripheral model), vendor V1.25",
            "; guest console (UART 0xF0037010) of trial 25-poc.  Host sent stream A (wrong byte sum,",
            "; target 0xF8000000) to TCP port 9100 - no login, no credential:"]
    import shlex
    poc = [l.rstrip() for l in Path(a.bad, "poc.log").read_text().splitlines() if "A_bad_checksum" in l][:1]
    keep = r"RawdTask\] accept|Client address|RawdWorkTask\] begin|Get NIC data|pjlif_UELCmdProc|DWN_DOWNLOAD|RDFirmware|Firmware header|Header\[|Reading \d+ bytes|ReadFirmwareData|checksum|DWN_ERR|wait for FW download"
    sel = window(con, r"RawdTask\] accept a new connection", r"wait for FW download timeout", keep)
    lines = head + ["$ " + poc[0][:100]] + ["---- guest console ----"] + sel
    render(dict(output=img / "3_emulation.png", lang="text", start_line=1,
                hl_lines=hl(lines, r"accept a new connection", r"pjlif_UELCmdProc", r"DWN_DOWNLOAD_LPC_FW_6",
                            r"Header\[8\]", r"ReadFirmwareData: \d+ \d+", r"checksum ERROR"),
                title="Full-system QEMU, guest console: stream A (wrong sum) on TCP/9100 is rejected by the additive checksum",
                code="\n".join(lines)), specs)

    # ---- 4: full-system, forged stream accepted
    con = Path(a.forged, "console.log").read_text(errors="replace").splitlines()
    poc = [l.rstrip() for l in Path(a.forged, "poc.log").read_text().splitlines() if l.startswith("B_forged")][:1]
    keep = (r"RawdTask\] accept|Client address|RawdWorkTask\] begin|Get NIC data|pjlif_UELCmdProc|DWN_DOWNLOAD|RDFirmware|"
            r"Firmware header|Header\[|Reading \d+ bytes|ReadFirmwareData|checksum|DWN_ERR|Done\. No errors|Power cycle|SPI_EraseFlash|SPI_WriteFlash|Progress")
    sel = window(con, r"RawdTask\] accept a new connection", r"Power cycle to continue", keep, limit=34)
    dma = [l.rstrip() for l in Path(a.forged, "dma_excerpt.log").read_text().splitlines()][1:]
    fdiff = Path(a.forged, "flash_diff.txt").read_text().splitlines()[:10]
    head = ["; same VM, trial 26-forged.  Host sent stream B (correct additive sum, attacker data, target",
            "; 0xF8000000 = boot-loader area) to TCP port 9100 - no login, no credential:"]
    lines = (head + ["$ " + poc[0][:100], "---- guest console ----"] + sel +
             ["---- flash DMA log of the peripheral model (dma.log line numbers kept) ----"] + dma +
             ["---- flash_diff.py 1.25.brn state.bin  (emulated flash after the run) ----"] + [l[:112] for l in fdiff])
    render(dict(output=img / "4_emulation.png", lang="text", start_line=1,
                hl_lines=hl(lines, r"Header\[8\]", r"ReadFirmwareData: Firmware checksum correct",
                            r"W off=00000000", r"Done\. No errors", r"Power cycle to continue",
                            r"sector 0x000000", r"after run"),
                title="Full-system QEMU, guest console + emulated flash: forged stream B is accepted and programmed at the attacker's target",
                code="\n".join(lines)), specs)

    # ---- 5: Unicorn transcripts
    u = Path(a.unicorn)
    def pick(name, pats):
        return ["; --- %s ---" % name] + [l.rstrip()[:112] for l in (u / name).read_text().splitlines()
                                          if any(re.search(p, l) for p in pats)]
    pats = [r"^== stream", r"^   header:", r"^   data byte sum", r"ReadFirmwareData: \d+ \d+", r"Firmware checksum (correct|ERROR)",
            r"LoaderVersion: V", r"FWprogram, 0x", r"EraseSector", r"\[trace\]", r"BIOSfirmwareExecute -",
            r"DMA model", r"emulated flash (changed|unchanged)"]
    lines = (["; Unicorn (user-mode) emulation of the unmodified V1.25 application image: firmware_Update 0x34C18C is",
              "; entered directly; environment (stream, malloc, logger, SPI flash, OS services) is modelled and logged.",
              "; (transcripts in poc/evidence/unicorn/)"] +
             pick("A_bad_checksum.log", pats) + pick("B_forged_bootrom.log", pats) +
             pick("C_forged_app.log", pats) + pick("D_ram_exec.log", pats))
    marks = hl(lines, r"checksum ERROR", r"vendor logger 0x35cc14\] ReadFirmwareData: Firmware checksum correct",
               r"EraseSector", r"\[trace\]", r"flash changed")
    marks += [k + 1 for k, l in enumerate(lines) if "flash unchanged" in l][:1]
    render(dict(output=img / "5_emulation.png", lang="text", start_line=1,
                hl_lines=sorted(set(marks)),
                title="Unicorn: vendor update path on 4 attacker streams (A rejected, B/C flashed, D executed)",
                code="\n".join(lines)), specs)
    for f in img.glob("*.html"):
        f.unlink()


if __name__ == "__main__":
    sys.exit(main())
