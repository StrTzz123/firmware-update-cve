#!/usr/bin/env python3
"""Build the three static-evidence screenshots from the real U-Boot disassembly (capstone) of the firmware image.
usage: mkshots_static.py <SMT_X11AST2500_171_20.bin> <report_dir>   (writes image/N.png via tools/shot/shot.py)"""
import json, os, subprocess, sys
flash, report = sys.argv[1:3]
armdis = os.path.join(os.path.dirname(os.path.abspath(__file__)), "armdis.py")
shot = "/home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py"


def listing(ranges, notes):
    rows = []
    for k, (start, end) in enumerate(ranges):
        if k:
            rows.append("         ...")
        out = subprocess.run([sys.executable, armdis, flash, "0x%x" % start, "0x%x" % end],
                             capture_output=True, text=True).stdout
        for line in out.splitlines():
            addr_s, raw, rest = line.split(":", 2)
            addr = int(addr_s, 16)
            lit = ""
            if ";" in rest:
                rest, lit = rest.split(";", 1)
                lit = "  ;" + lit.strip()
            note = notes.get(addr, "")
            rows.append("%-8s %s  %-42s%s%s" % (addr_s + ":", raw.strip(), " ".join(rest.split()), lit,
                                                 ("   ; -- " + note) if note else ""))
    return rows


UB = "flash 0x0-0x40000 (U-Boot 2013.01, Supermicro/ASpeed build): "
shots = [
    ("1.png", UB + "ReceiveFWData 0x27570-0x27614 -- the only integrity gate of the update engine",
     [(0x27570, 0x27618)],
     {0x27578: "ctx->0x468 = bytes received for the 0x16F0000 image - 0x10000",
      0x27584: "scan start = DDR staging + 0x1700000 + (x & ~0x3F)",
      0x27590: "lower bound of the scan: 4 KiB window",
      0x27598: 'string 0x34665 = "[error] Cannot find a FW tag."',
      0x275a4: 'string 0x34684 = "SMCIs_FW" (8 bytes)',
      0x275a8: "strlen()",
      0x275cc: 'memcmp(p, "SMCIs_FW", 8) -- no digest, no signature',
      0x275d8: "candidate[+0x12]",
      0x275dc: "must equal constant 0x71",
      0x275e4: "candidate[+0x1b]",
      0x275e8: "must equal constant 0x17",
      0x275f0: "no match: next candidate, 0x40 bytes down",
      0x27600: "ucBurn = 1 : the burn loop may now write flash",
      0x27610: 'string 0x3468d = "ReceiveFWData: ucBurn=%d !! "',
      0x27614: "printf()"},
     [[0x275a4, 0x275a8], [0x275cc, 0x275ec], 0x27600]),
    ("2.png", UB + "KCS command dispatcher 0x27734 -- OEM commands 0x14-0x17 reach the update handlers with no authentication and no verification step",
     [(0x27734, 0x277e4)],
     {0x27740: "channel context = 0x4abbc + ch * 0xd0",
      0x27744: "0xc1 = response netFn byte",
      0x27748: "netFn/lun byte of the request (message byte [2])",
      0x27758: "netFn 6 (App): only a canned reply is produced",
      0x27770: "netFn 0x3e (Supermicro OEM): update protocol",
      0x277a4: "command byte (message byte [3])",
      0x277b0: "jump table below: cmd - 0x14 -> handler",
      0x277b8: "jump table: 0x27310 / 0x273ec / 0x2764c / 0x276ac",
      0x277c8: "cmd 0x14 SendBlockInfo {BurnAddr, EraseSize, ImageSize, blk, count}",
      0x277d0: "cmd 0x15 ReceiveFWData (image bytes)",
      0x277d8: "cmd 0x16 start",
      0x277e0: "cmd 0x17 status"},
     [[0x27770, 0x27774], [0x277a4, 0x277b0], [0x277c8, 0x277e0]]),
    ("3.png", UB + "burn loop 0x28084-0x281c4 -- erase+write of every host-defined block, gated only by ucBurn",
     [(0x28084, 0x280f0), (0x2811c, 0x28178), (0x28194, 0x281c8)],
     {0x28084: "ucBurn (set only by the SMCIs_FW constant match)",
      0x28094: "ucBurn == 0 -> nothing is written",
      0x28098: "count = number of block descriptors supplied by the host",
      0x280b0: "BurnAddr of the last descriptor",
      0x280c0: "0x1fc0000 -> that block (U-Boot env) is bypassed",
      0x280e8: 'string 0x346c2 = "FW UPDATE ING: total update:%d, updating:%d !! "',
      0x28100: "ImageSize, BurnAddr: taken verbatim from the host's SendBlockInfo",
      0x28130: "dst = flash base 0x20000000 + BurnAddr (no range check)",
      0x28134: "src = DDR staging buffer + BurnAddr",
      0x28170: "burn_chunk(): SPI erase + write of the staged bytes, no digest / signature check",
      0x2817c: 'string 0x3474b = "Bypass U-Boot env."',
      0x28198: "progress = 100 %",
      0x281a4: 'string 0x3475f = "BURN COMPLETE !! "',
      0x281b8: 'string 0x33cb8 = "n"',
      0x281bc: 'string 0x345d1 = "smcifcheck"',
      0x281c0: 'setenv("smcifcheck", "n")'},
     [[0x28084, 0x28094], [0x28130, 0x28134], 0x28170, 0x281a4, [0x281b8, 0x281c0]]),
]
os.makedirs(os.path.join(report, "image"), exist_ok=True)
for name, title, ranges, notes, hl in shots:
    rows = listing(ranges, notes)
    idx = {int(r.split(":")[0], 16): i + 1 for i, r in enumerate(rows) if r[:8].strip().isalnum()}
    hl_lines = [[idx[h[0]], idx[h[1]]] if isinstance(h, list) else idx[h] for h in hl]
    spec = {"output": os.path.join(report, "image", name), "lang": "text", "start_line": 1, "hl_lines": hl_lines,
            "title": title, "code": "\n".join(rows) + "\n"}
    os.makedirs(os.path.join(report, "poc", "evidence", "shot_specs"), exist_ok=True)
    with open(os.path.join(report, "poc", "evidence", "shot_specs", name + ".json"), "w") as f:
        json.dump(spec, f)
    subprocess.run([sys.executable, shot, os.path.join(report, "poc", "evidence", "shot_specs", name + ".json")], check=True)
    print(name, len(rows), "rows, max line width", max(len(r) for r in rows))
