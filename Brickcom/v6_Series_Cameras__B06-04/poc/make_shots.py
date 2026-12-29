#!/usr/bin/env python3
"""Render the B06-04 report screenshots with tools/shot/shot.py from REAL evidence files.

  image/1.png            libfwupgrade.so  fw_upgrade@0x23BC check chain  +  check_main_crc@0x10C0
  image/2.png            libfwupgrade.so  take_sub_file_from_fw@0x148C  (sub CRC, sprintf "/tmp/%s")
  image/3.png            libfwupgrade.so  deal_extraction_file@0x1F78   (sprintf + system, mtd1 and mtd0)
  image/4_emulation.png  guest transcript, control + attacker-built image (full-system QEMU)
  image/5_emulation.png  guest transcript, tampered vendor image + HTTP probes of the web entry

Usage: python3 -I make_shots.py <report_dir>
The disassembly text comes from emulation_evidence/poc_fullsystem/static/disasm/*.txt (poc/disasm.py),
the transcripts from emulation_evidence/poc_fullsystem/{transcript.txt,run.json}.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"


def load(evid, name):
    return (evid / "static/disasm" / name).read_text().splitlines()


def addr(line):
    m = re.match(r"\s*([0-9a-f]{4,6})\s{4}(\S+)\s*(.*)$", line)
    return int(m.group(1), 16) if m else None


def tidy(line):
    m = re.match(r"\s*([0-9a-f]{4,6})\s{4}(\S+)\s*(.*)$", line)
    a, mn, rest = m.group(1), m.group(2), m.group(3)
    rest = re.sub(r"; \[r\d\]=0x[0-9a-f]+", "", rest)
    if mn in ("b", "bl", "bne", "beq", "bls", "bhi", "blt", "bge", "ble", "bgt", "bhs", "blo", "blx"):
        rest = rest.replace("#0x", "")          # branch targets: plain hex address
    rest = re.sub(r"^(.*)<([\w]+@plt)>", r"\1<\2>", rest)
    return "%5s  %-7s %s" % (a, mn, rest)


def grab(lines, lo, hi):
    out = []
    for ln in lines:
        a = addr(ln)
        if a is not None and lo <= a <= hi:
            out.append(tidy(ln))
    return out


def idx(block, prefix):
    for i, ln in enumerate(block):
        if ln.startswith(" " + prefix) or ln.lstrip().startswith(prefix):
            return i
    raise SystemExit("line %r not found" % prefix)


def find(block, needle, nth=0):
    hits = [i for i, ln in enumerate(block) if needle in ln]
    if len(hits) <= nth:
        raise SystemExit("%r #%d not found in block" % (needle, nth))
    return hits[nth]


def shot(out, title, lines, hl, lang="text"):
    for ln in lines:
        assert "\n" not in ln, ln
    spec = dict(output=str(out), lang=lang, start_line=1, hl_lines=[[h + 1, h + 1] for h in sorted(set(hl))],
                title=title, code="\n".join(lines) + "\n")
    sp = out.parent.parent / "_work/shots" / (out.stem + ".json")
    sp.parent.mkdir(parents=True, exist_ok=True)
    sp.write_text(json.dumps(spec, indent=1))
    r = subprocess.run([sys.executable, str(SHOT), str(sp)], capture_output=True, text=True)
    print((r.stdout + r.stderr).strip()[-160:])
    wide = max(len(ln) for ln in lines)
    print("  %d lines, max width %d" % (len(lines), wide))


def main():
    rd = Path(sys.argv[1]).resolve()
    evid = rd / "emulation_evidence/poc_fullsystem"
    img = rd / "image"
    img.mkdir(exist_ok=True)
    fw = load(evid, "23bc+68c.txt")
    take = load(evid, "148c+234.txt")
    deal = load(evid, "1f78+404.txt")
    mcrc = load(evid, "10c0+80.txt")
    H = "; ---- lib/libfwupgrade.so (ARMv5TE, PIC; r4 = GOT base 0xB620) ----"
    H2 = "; "

    # ---- image 1: the complete gate in fw_upgrade + check_main_crc
    b = [H, H2 + "fw_upgrade@0x23BC: all checks before any sub-image is accepted"]
    b += grab(fw, 0x24D8, 0x2580)
    b += ["", H, H2 + "check_main_crc@0x10C0: crc32 over the file, header field +0x38 zeroed"]
    b += grab(mcrc, 0x10CC, 0x1134)
    hl = []
    for a in ("2500", "2538", "2514", "254c", "257c"):
        hl.append(idx(b, a))
    for a in ("110c", "10e8", "10f4"):
        hl.append(idx(b, a))
    shot(img / "1.png", "lib/libfwupgrade.so @ 0x23BC fw_upgrade (0x24D8-0x2580) + @ 0x10C0 check_main_crc - "
         "magic / CRC-32 / brand: no signature is ever checked", b, hl)

    # ---- image 2: take_sub_file_from_fw
    b = [H, H2 + "take_sub_file_from_fw@0x148C: sub CRC-32, then sprintf(\"/tmp/%s\", filename)"]
    b += grab(take, 0x150C, 0x15B8)
    hl = [idx(b, a) for a in ("1538", "1574", "1584", "15a0", "15b8")]
    shot(img / "2.png", "lib/libfwupgrade.so @ 0x148C take_sub_file_from_fw (0x150C-0x15B8) - "
         "sub-image CRC-32 and unfiltered filename -> /tmp/<filename>", b, hl)

    # ---- image 3: deal_extraction_file
    b = [H, H2 + "deal_extraction_file@0x1F78 (r0 = image_type, r1 = \"/tmp/<filename>\"): type 1 -> mtd1"]
    b += grab(deal, 0x1FB0, 0x2064)
    n1 = len(b)
    b += ["", H, H2 + "deal_extraction_file@0x1F78: type 0x30000001 -> erase + write mtd0 (boot)"]
    b += grab(deal, 0x225C, 0x22DC)
    hl = [n1 - 1 - x for x in range(0)]
    hl = [idx(b, a) for a in ("1fd4", "1ff0", "2010", "2018", "202c", "2064", "2038", "2058",
                              "227c", "2298", "22bc", "22c4", "22d8")]
    shot(img / "3.png", "lib/libfwupgrade.so @ 0x1F78 deal_extraction_file (0x1FB0-0x2064, 0x225C-0x22DC) - "
         "sprintf(... %s ..., path); system(path) as root for mtd1 and mtd0", b, hl)

    # ---- image 4 / 5: guest transcript
    t = [ln.rstrip() for ln in (evid / "transcript.txt").read_text().split("\n")]
    t = [ln for ln in t if ln.strip() != ""]
    i_ctx = find(t, "--- context ---")
    i1 = find(t, "=== [1]")
    i3 = find(t, "=== [3]")
    iend = find(t, "=== END B06-04")
    head = [t[0]] + [ln for ln in t[i_ctx:i1] if "applet not found" not in ln and not ln.endswith(".html")]
    def wrap_sha(ln):
        return re.sub(r"(\S+\.img): sha256 ([0-9a-f]{64}) \((host[^)]*)\)",
                      lambda m: "%s sha256 (%s):" % (m.group(1), m.group(3).replace("host, ", "")) + "\n" + m.group(2), ln)

    def flat(lst):
        out = []
        for ln in lst:
            out += ln.split("\n")
        return out

    head = flat(wrap_sha(ln) for ln in head)
    part1 = flat(wrap_sha(ln) for ln in t[i1:i3])
    t = flat(wrap_sha(ln) for ln in t)
    b = ["; ---- real guest transcript (poc_fullsystem/transcript.txt, virtio-serial port of the VM) ----"]
    b += head
    b += part1
    hl = [find(b, "CRC Error"), find(b, "file name:a;id>pwned;#"), find(b, "CRC check :passed"),
          find(b, "File Path:/tmp/a;id>pwned;#"), find(b, "system() -> flashcp -v /tmp/a"),
          find(b, "uid=0(bR1Ckc0MLpCa3) gid=0(root)")]
    shot(img / "4_emulation.png", "Full-system QEMU (qemu-system-arm virt, vendor rootfs initramfs): unmodified "
         "/camera_bin/bin/fwupgrade - control vs attacker-built image", b, hl)

    rec = json.loads((evid / "run.json").read_text())
    b = ["; ---- real guest transcript (continued): vendor image, 1 kernel payload byte + kernel filename changed ----"]
    b += t[i3:iend + 1]
    b += ["", "; ---- host side: HTTP requests to the vendor mini_httpd of the same VM via 127.0.0.1:%d "
          "(probes.txt, run.json) ----" % rec["host_port"]]
    for q in rec["requests"]:
        b.append("%2d  %-24s %-4s %-30s auth=%-15s" % (q["n"], q["status"], q["method"], q["path"], q["auth"]))
        b.append("      %s" % q["label"])
    hl = [find(b, "file name:a;id>pwned;#")] + [find(b, "CRC check :passed", k) for k in range(4)]
    hl += [find(b, "system() -> flashcp -v /tmp/a"), find(b, "uid=0(bR1Ckc0MLpCa3) gid=0(root)"),
           find(b, "HTTP/1.1 401 Unauthorized", 2), find(b, "HTTP/1.1 401 Unauthorized", 3)]
    shot(img / "5_emulation.png", "Full-system QEMU: tampered vendor image accepted (4x CRC check :passed), root "
         "command injected; web entry /upgradeFirmware.cgi -> 401 without credentials", b, hl)


if __name__ == "__main__":
    main()
