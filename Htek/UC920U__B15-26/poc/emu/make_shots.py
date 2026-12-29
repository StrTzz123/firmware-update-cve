#!/usr/bin/env python3
"""B15-26: render the report screenshots with tools/shot/shot.py from the saved evidence.

  python3 make_shots.py <evidence_dir> <codex_emulation_evidence_dir> <image_dir>

Every line of every image is copied verbatim from the files in <evidence_dir>
(disassembly, qemu-arm transcripts) or from the full-system logs recorded by the
Codex emulation run in <codex_emulation_evidence_dir>.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
ev, codex, img = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
img.mkdir(parents=True, exist_ok=True)
specs = Path(sys.argv[4]) if len(sys.argv) > 4 else img.parent / "_work" / "shots"
specs.mkdir(parents=True, exist_ok=True)


def render(name, title, lines, lang="text", hl=()):
    spec = {"output": str(img / name), "lang": lang, "start_line": 1, "hl_lines": list(hl), "title": title,
            "code": "\n".join(lines) + "\n"}
    sp = specs / (name.replace(".png", ".json"))
    sp.write_text(json.dumps(spec, indent=1))
    subprocess.run([sys.executable, SHOT, str(sp)], check=True)
    print("wrote", img / name, f"({len(lines)} lines)")


# ---------------------------------------------------------------- disassembly
text = (ev / "gate_disasm.txt").read_text().splitlines()
sections, cur = {}, None
for ln in text:
    m = re.match(r"=== (.*)  @ voip\+(0x[0-9a-f]+)", ln)
    if m:
        cur = (m.group(1), int(m.group(2), 16))
        sections[cur] = []
    elif cur and ln.strip():
        sections[cur].append(ln)


def pick(title_kw, ranges):
    out = []
    for (t, _), lines in sections.items():
        if title_kw not in t:
            continue
        for ln in lines:
            parts = ln.split(None, 3)
            try:
                addr = int(parts[0], 16)
            except ValueError:
                continue
            if any(a <= addr <= b for a, b in ranges):
                out.append(re.sub(r"\s+", " ", ln[:170]))
    return out


def addr_of(ln):
    try:
        return int(ln.split()[0], 16)
    except (ValueError, IndexError):
        return None


def idx(lines, *addrs):
    return [i + 1 for i, ln in enumerate(lines) if addr_of(ln) in addrs]


def rng(lines, lo, hi):
    return [i + 1 for i, ln in enumerate(lines) if addr_of(ln) is not None and lo <= addr_of(ln) <= hi]


# image 1: the gate on the apply-firmware path
l1 = pick("apply firmware", [(0x195FF4, 0x19601C)])
l1 += ["        ..."]
l1 += pick("UpgradeImpl_CheckRomFile", [(0x18DE64, 0x18DED8), (0x18DF74, 0x18DFA0)])
hl1 = rng(l1, 0x18DE94, 0x18DEBC) + idx(l1, 0x18DECC, 0x18DED0, 0x18DED4) + rng(l1, 0x18DF74, 0x18DFA0) + [4, 8]
render("1.png", "usr/bin/voip (fw920U.rom 2.42.6.7.123) - UpgradeImpl_CheckRomFile @ voip+0x18de64: length formula + hl_common_file_check, no signature step",
       l1, hl=hl1)

# image 2: what hl_common_file_check really does (16-bit sum + plain MD5, two fixed constants)
l2 = pick("hl_common_file_calcAddValue", [(0x4A8A38, 0x4A8A60), (0x4A8AB8, 0x4A8AD4)])
l2 += ["        ..."]
l2 += pick("hl_common_file_check", [(0x4A8C84, 0x4A8C8C), (0x4A8CA0, 0x4A8CD4), (0x4A8D08, 0x4A8D14),
                                    (0x4A8E7C, 0x4A8EA8), (0x4A8EAC, 0x4A8ECC)])
hl2 = (idx(l2, 0x4A8AC0, 0x4A8AC4) + idx(l2, 0x4A8C84, 0x4A8C8C) + idx(l2, 0x4A8CA0, 0x4A8CA4, 0x4A8CC4, 0x4A8CCC, 0x4A8CD0)
       + idx(l2, 0x4A8D08, 0x4A8D10) + rng(l2, 0x4A8E7C, 0x4A8EA8) + idx(l2, 0x4A8EAC, 0x4A8EC4, 0x4A8ECC))
render("2.png", "usr/bin/voip - hl_common_file_calcAddValue @ voip+0x4a8a00 / hl_common_file_check @ voip+0x4a8bd8: u16 sum must be 0, plain MD5 compared with head[0x3f0]",
       l2, hl=hl2)

# ---------------------------------------------------------------- qemu-user transcripts
tr = (ev / "l2_transcript.txt").read_text().splitlines()
KEEP = re.compile(r"^(#{4} \[|file      :|length    :|addsum16  :|md5       :|gate      :|I/R_CHECK|FileLen |"
                  r"E/R_CHECK: \(\d+\) File|E/UPGRADE|UpgradeImpl_CheckRomFile ret|exit status)")


def block(names, keep_bytes=False):
    out, on = [], False
    for ln in tr:
        if ln.startswith("####"):
            on = any(f"[{n}]" in ln for n in names)
        if not on or not ln.strip():
            continue
        if re.match(r"E/R_CHECK: \((981|987)\) [0-9a-f]{2} $", ln):
            if not keep_bytes and (not out or not out[-1].startswith("        [...")):
                out.append("        [... 16 per-byte digest log lines omitted ...]")
            continue
        if KEEP.match(ln):
            out.append(ln)
    return out


def mark(lines, *subs):
    return [i + 1 for i, ln in enumerate(lines) if any(s in ln for s in subs)]


l3 = block(["fw920U.rom", "tampered.rom", "tampered_sumfix.rom"])
render("3_emulation.png",
       "qemu-arm 10.2.1 (user mode) - vendor gate run on the vendor image and on two tampered copies: poc/emu/run_matrix.sh, verbatim output",
       l3, hl=mark(l3, "File  Digest check OK", "ret=0x00000000", "AddSum err", "Digest check Fail!", "ROM file Check Fail!", "ret=0xfffffffe"))

bd = (ev / "l2_backdoor.txt").read_text().splitlines()
bp = (ev / "build_poc.log").read_text().splitlines() if (ev / "build_poc.log").exists() else []
bp = [ln for ln in bp if re.match(r"== [125]\.|vendor  overlay|PoC     overlay|rebuilt RES_COM|wrote forged", ln)]
l4 = ["$ poc/build_poc.sh _work"] + bp + [""] + block(["forged.rom"]) + [""] + bd
render("4_emulation.png",
       "qemu-arm 10.2.1 (user mode) - forged.rom (overlay/wpa_supplicant replaced, header recomputed) accepted by the vendor gate; PoC overlay binary executed",
       l4, hl=mark(l4, "PoC     overlay", "wrote forged", "gate      : PASS", "File  Digest check OK", "ret=0x00000000",
                   "connected to", "uid=0(root)", "BACKDOOR-SHELL-OK"))


# ---------------------------------------------------------------- full-system record (Codex run)
def grep(path, pat, maxn=40):
    return [f"{i + 1}:{ln}" for i, ln in enumerate(Path(path).read_text(errors="replace").splitlines()) if re.search(pat, ln)][:maxn]


bj = [ln for ln in (codex / "boot.json").read_text().splitlines() if ln.strip()]
ns = [ln for ln in (codex / "romres" / "netstat.txt").read_text().splitlines() if "LISTEN" in ln or "Active Internet" in ln]
pe = [ln for ln in (codex / "romres" / "probes.stderr").read_text().splitlines() if "curl" in ln or "Recv failure" in ln or "> GET" in ln]
cl = grep(codex / "console.log", r"ubiattach: error|times restart voip|DSPGRomUpgrade\.c\] RomUpgrade onRestartFinish|Last upgrade rom failed|HPR FileManager try extract com res|No voip Timeout")
q = (codex / "romres" / "qemu.cmd").read_text().split()       # options that take a value, shown as "flag value"
q = [a + " " + b for a, b in zip(q, q[1:]) if a in ("-M", "-cpu", "-m", "-accel", "-kernel", "-netdev")]
l5 = (["$ qemu-system-arm command of the romres round (emulation_evidence/romres/qemu.cmd)"] + q
      + ["$ emu_boot_probe.py --rootfs rootfs --probe \"GET /\"      (emulation_evidence/boot.json)"] + bj
      + ["$ guest: netstat -tnl  (6 snapshots, uptime 17-91 s; emulation_evidence/netstat.txt)"] + sorted(set(ns))
      + ["$ host: curl http://127.0.0.1:55963/  -> guest 192.168.0.1:80  (emulation_evidence/romres/probes.stderr)"] + pe
      + ["$ guest console  (emulation_evidence/console.log, line numbers kept)"] + cl)
render("5_emulation.png", "full-system QEMU record of the earlier Codex run: firmware boots to runlevel 5 but the vendor web server never listens, so the gate was exercised under qemu-arm",
       l5, hl=mark(l5, "NoWebDaemon", "LISTEN", "Recv failure", "curl: (56)", "times restart voip", "No voip Timeout"))
