#!/usr/bin/env python3
"""Build the five screenshot specs of the B10-12 report from real evidence files and render them.

usage: python3 -I make_shots.py <report_dir> <bdpprog>
Every snippet is taken verbatim from a file on disk (annotated disassembly of the real bdpprog, the host
re-verification transcript, the qemu-user transcript, the Level-1 evidence transcript); long lines are only
broken at blanks.  Listing line numbers are 1..N; hl_lines are computed from them.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

RD = Path(sys.argv[1]).resolve()
LOGS = RD / "_work" / "logs"
IMG = RD / "image"
SPECS = RD / "_work" / "shot_specs"
SHOT = Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py"


def wrap(line, width=106):
    out, cur = [], line
    for _ in range(20):
        if len(cur) <= width:
            break
        cut = cur.rfind(" ", 0, width)
        if cut <= len(cur) - width + 20:
            cut = cur.find(" ", width)
        if cut < 0:
            break
        out.append(cur[:cut])
        cur = "      " + cur[cut:].lstrip()
    out.append(cur)
    return out


class Listing:
    def __init__(self):
        self.lines, self.hl = [], []

    def add(self, text, hl=False):
        parts = wrap(text)
        if hl:
            self.hl.extend(range(len(self.lines) + 1, len(self.lines) + 1 + len(parts)))
        self.lines.extend(parts)

    def add_file(self, path, hl_pred):
        for l in open(path, encoding="utf-8", errors="replace").read().split("\n"):
            if l.strip():
                self.add(l, bool(hl_pred and hl_pred(l)))

    def spec(self, name, title, lang="text"):
        n = len(self.lines)
        assert max(len(l) for l in self.lines) <= 114, max(len(l) for l in self.lines)
        assert all(1 <= h <= n for h in self.hl), (min(self.hl), max(self.hl), n)
        sp = SPECS / (name + ".json")
        json.dump({"output": str(IMG / (name + ".png")), "lang": lang, "start_line": 1,
                   "hl_lines": sorted(set(self.hl)), "title": title, "code": "\n".join(self.lines)},
                  open(sp, "w"), indent=1)
        return sp


def dis_lines(path, lo, hi):
    """(address, text) for the annotated disassembly lines with lo <= address < hi (bytes column dropped)."""
    out = []
    for l in open(path, encoding="utf-8"):
        m = re.match(r"^([0-9a-f]+): (\S+)\s+(\S+)\s*(.*)$", l.rstrip("\n"))
        if m and lo <= int(m.group(1), 16) < hi:
            out.append((int(m.group(1), 16), "%-7s %-8s %s" % (m.group(1) + ":", m.group(3), re.sub(r"\s+", " ", m.group(4)).strip())))
    assert out and out[0][0] == lo, (hex(lo), hex(out[0][0]) if out else None)
    return out


def add_dis(L, path, ranges, hl_addr):
    for i, (lo, hi) in enumerate(ranges):
        if i:
            L.add("        ...")
        for a, t in dis_lines(path, lo, hi):
            L.add(t, a in hl_addr)


# ---- 1: where the "trusted" digest comes from -----------------------------------------------------------------
L = Listing()
L.add("; /usr/local/bin/bdpprog (B-HM60BSPWWB-1016.3.RUF -> squashfs 0x3C5BF0), ELF32 ARM EABI5, stripped, Thumb code")
L.add("; sub_82CE34 = the .RUF integrity check of the <UPG> module (called with the candidate .RUF path in r0)")
D = LOGS / "dis_md5fn.txt"
add_dis(L, D, [(0x82CE5A, 0x82CE98)], {0x82CE5C, 0x82CE76, 0x82CE7A, 0x82CE80, 0x82CE84, 0x82CE96})
add_dis(L, D, [(0x82CEAA, 0x82CED4)], {0x82CEAC, 0x82CEB0, 0x82CEC0, 0x82CEC4})
add_dis(L, D, [(0x82CEF4, 0x82CF18)], {0x82CEFA, 0x82CF02, 0x82CF06, 0x82CF12})
s1 = L.spec("1", "rootfs/usr/local/bin/bdpprog: sub_82CE34 @ 0x82CE5A-0x82CF14 - reference digest is read from the image's own trailer")

# ---- 2: MD5 over [0, CHECKSUM_HEADER) and the decision ---------------------------------------------------------
L = Listing()
L.add("; /usr/local/bin/bdpprog, sub_82CE34 (continued): MD5 over file[0 : offset(CHECKSUM_HEADER)), compared with the")
L.add("; digest copied out of the same file; no key, no signature, nothing else is consulted")
add_dis(L, D, [(0x82CF18, 0x82CF34)], {0x82CF26, 0x82CF2C, 0x82CF2E})
add_dis(L, D, [(0x82CF68, 0x82CF82)], {0x82CF6E, 0x82CF7E})
add_dis(L, D, [(0x82CFB2, 0x82CFC8)], {0x82CFC0, 0x82CFC4})
add_dis(L, D, [(0x82CFCC, 0x82CFDA)], {0x82CFD8})
add_dis(L, D, [(0x82CFDC, 0x82CFEA)], {0x82CFE8})
add_dis(L, D, [(0x82CFEC, 0x82D00A)], {0x82CFF8, 0x82CFFE})
s2 = L.spec("2", "rootfs/usr/local/bin/bdpprog: sub_82CE34 @ 0x82CF18-0x82D008 - MD5_Init/Update/Final + strcmp, returns 1 / 0 / -2 / -1")

# ---- 3: host re-verification ------------------------------------------------------------------------------------
L = Listing()
L.add("$ python3 -I _work/scripts/ruf_check.py _work/x/B-HM60BSPWWB-1016.3.RUF      # static re-check on the server")
L.add_file(LOGS / "ruf_check.txt", lambda l: "MATCH" in l or "embedded digest" in l or "md5(RUF[0:0x" in l)
L.add("")
L.add("$ python3 -I poc/tamper_ruf.py _work/x/B-HM60BSPWWB-1016.3.RUF _work/t      # PoC: change 1 byte, recompute MD5")
L.add_file(LOGS / "tamper.txt", lambda l: l.startswith("tampered_"))
s3 = L.spec("3", "host re-verification: shipped md5 == md5(RUF[0:0x697D9CE)); tamper_ruf.py re-'signs' a modified image (no key)")

# ---- 4: qemu-user transcript (bash poc/emu/run_l2.sh > _work/logs/l2_run.txt) --------------------------------
raw = (LOGS / "l2_run.txt").read_text().split("\n")
L = Listing()
L.add("$ bash poc/emu/run_l2.sh _work/rootfs _work/rootfs/usr/local/bin/bdpprog _work/t _work      # qemu-arm 10.2.1, armel")
L.add("# unshare -Urmnpf --kill-child=SIGKILL python3 jail_run.py <jail> --ro-bind <rootfs>/{lib,usr/lib,usr/local/lib}")
L.add("#     --bindfile /dev/{null,zero,urandom} --bindfile <image>:/data/image.ruf -- /tmp/qemu-arm -L /")
L.add("#     -E LD_LIBRARY_PATH=/usr/local/lib:/usr/lib:/lib /lab/bdpprog.md5        # guest exit status = sub_82CE34()")
scenario = None
for l in raw:
    if l.startswith("stub @"):
        L.add(l)
    elif l.startswith("sub_82CE34.."):
        L.add(l, True)
    elif l.startswith("### scenario:"):
        if scenario is not None:
            L.add("")
        L.add(l, True)
    elif re.match(r"# image sha256 [0-9a-f]{64}", l):
        m = re.match(r"# image sha256 ([0-9a-f]{64})  size (\d+)  CHECKSUM_HEADER @ (.*)$", l)
        L.add("# image sha256 %s" % m.group(1))
        L.add("#            size %s  CHECKSUM_HEADER @ %s" % (m.group(2), m.group(3)))
    elif l.startswith("# md5(image[0:"):
        m = re.match(r"(# md5\(image\[0:0x[0-9a-f]+\]\) = [0-9a-f]{32})   (shipped trailer: .*)$", l)
        L.add(m.group(1))
        L.add("#            " + m.group(2))
    elif l.startswith("# sub_82CE34 return value") or l.startswith("# HARNESS ERROR"):
        L.add(l, True)
    elif l.startswith("#     -E "):
        L.add("#     (image under test: %s)" % l.split("# image: ", 1)[1])
s4 = L.spec("4_emulation", "Level-2 emulation (real output): vendor sub_82CE34 under qemu-arm on 3 images + 2 controls")

# ---- 5: Level-1 full-system boot (Codex pass), verbatim excerpts with file:line ----------------------------------
L = Listing()
L.add("$ bash poc/emu/l1_evidence.sh > _work/logs/l1_evidence.txt      # excerpts of emulation_evidence/ (Codex pass)")
L.add_file(LOGS / "l1_evidence.txt", lambda l: ("bdpprog exit=127" in l or "loading shared libraries" in l or "NoWebDaemon" in l
                                                or l.endswith(":PASS") or "HTTP/1.1 200 OK" in l))
s5 = L.spec("5_fullsystem", "Level-1 full-system boot of the vendor rootfs (qemu-system-arm virt, Codex pass): upg app cannot load")

for s in (s1, s2, s3, s4, s5):
    r = subprocess.run([sys.executable, str(SHOT), str(s)], capture_output=True, text=True, timeout=180)
    print(Path(s).stem, "rc=%d" % r.returncode, (r.stdout + r.stderr).strip().split("\n")[-1][-150:])
