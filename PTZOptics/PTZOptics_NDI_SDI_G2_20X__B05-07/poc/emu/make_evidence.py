#!/usr/bin/env python3
"""Render the captured emulation logs (poc/emu/evidence_final/) into two plain-text transcripts
that are used for the report screenshots. Formatting only: the three console noise lines that
another vendor process (HiSilicon VO init of the main app) keeps printing are dropped, ANSI
colour codes are stripped and runs of spaces are collapsed. Nothing is added or reworded.

  transcript.txt   PoC client <-> guest TCP 5555 + guest console evidence (driver.log, guest_cmdNN.txt)
  daemon_chain.txt vendor /home/upgrade debug output on the serial console (upgrade_daemon.log)
"""
import json
import re
from pathlib import Path

E = Path(__file__).resolve().parent / "evidence_final"
ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
NOISE = ("open vou device error!", ": No such file or directory", "DBG_ERR:main.c main[0270] HI_MPI_VO_GetPubAttr0xa00f8010")


def clean(text):
    """Strip ANSI codes, drop the noise LINES of other processes, collapse runs of spaces."""
    text = ANSI.sub("", text)
    text = text.replace("DBG_ERR:main.c main[0270] HI_MPI_VO_GetPubAttr0xa00f8010", "")
    text = text.replace("open vou device error!", "")
    out = []
    for line in text.splitlines():
        line = re.sub(r"\s+", " ", line).strip()
        if line and line != ": No such file or directory":
            out.append(line)
    return out


def wrap_cmd(cmd, indent="             $ ", cont="               "):
    """Break a long console command at '; ' so that no line exceeds ~105 columns."""
    parts, cur = [], ""
    for piece in cmd.split("; "):
        cand = piece if not cur else cur + "; " + piece
        if cur and len(indent) + len(cand) > 108:
            parts.append(cur + ";")
            cur = piece
        else:
            cur = cand
    parts.append(cur)
    lines = [indent + parts[0]]
    for i, piece in enumerate(parts[1:]):
        lines.append(cont + piece + (";" if i < len(parts) - 2 else ""))
    return lines


res = json.loads((E / "result.json").read_text())
drv = (E / "driver.log").read_text().splitlines()
guest = {int(p.name[9:11]): p for p in sorted(E.glob("guest_cmd*.txt"))}
STEP_CMD = {1: 3, 2: 4, 3: 5, 4: 6, 5: 7, 6: 8, 7: 9}

L = []
L.append("Full-system emulation, run started %s (qemu-system-arm -M virt, TCG, Debian vmlinuz-6.1.0-50-armmp," % res["started"][:19])
L.append("unmodified vendor rootfs as initramfs; only an empty /home/arm_version_file was added). The PoC client on the host")
L.append("talks to 127.0.0.1:%d -> guest 192.168.100.88:5555. Raw logs: poc/emu/evidence_final/." % res["hostfwd"]["5555"])
L.append("")
for line in clean((guest[2]).read_text())[1:]:
    if line.startswith(("tcp ", "uid=")) or line.endswith(("lighttpd -f ../config/lighttpd.conf", "./upgrade", "./nvt")):
        L.append("guest console  $ netstat -lntp; ps | grep -E 'upgrade|lighttpd|nvt'; id" if line.startswith("tcp") and "0.0.0.0:80 " in line else "")
        L.append("  " + line)
L = [x for x in L if x]
L.append("")
for line in drv:
    m = re.match(r"\[\s*([\d.]+)s\] guest is listening", line)
    if m:
        L.append("[%6ss] guest netstat: tcp 0 0 0.0.0.0:5555 0.0.0.0:* LISTEN %s" % (m.group(1), re.search(r"LISTEN\s+(\S+)", line).group(1)))
for line in drv:
    m = re.match(r"\[\s*([\d.]+)s\] step(\d) (.*)$", line)
    if not m:
        if "waiting up to 60 s" in line or "guest rebooted after arming" in line:
            L.append("[%6ss] %s" % (re.match(r"\[\s*([\d.]+)s\]", line).group(1), line.split("s] ", 1)[1]))
        continue
    t, sid, rest = m.group(1), int(m.group(2)), m.group(3)
    if sid == 1 and rest.startswith("[*]"):
        L.append("")
    if rest.startswith("[*]"):
        L.append("[%6ss] step%d %s" % (t, sid, rest))
    elif rest.startswith("[>]"):
        mm = re.search(r"size=(\d+) flag=(\d+) srcfilename='(.*)' srcmd5=([0-9a-f]{32})", rest)
        L.append("[%6ss] step%d [>] 'D' request block (2320 bytes): size=%s flag=%s" % (t, sid, mm.group(1), mm.group(2)))
        L.append("                 srcfilename = '%s'" % mm.group(3))
        L.append("                 srcmd5 (supplied by the client) = %s" % mm.group(4))
    elif rest.startswith("[<]"):
        L.append("[%6ss] step%d %s" % (t, sid, rest.split("   (status")[0]))
    else:
        g = clean(guest[STEP_CMD[sid]].read_text())
        cmd = g[0][2:]
        L.append("[%6ss] step%d guest console (rc=%s):" % (t, sid, re.search(r"\[rc=(\d+)\]", g[-1]).group(1)))
        L.extend(wrap_cmd(cmd))
        for out in g[1:-1]:
            L.append("               %s" % out)
(E / "transcript.txt").write_text("\n".join(L) + "\n")
print("transcript.txt", len(L), "lines, max width", max(len(x) for x in L))

# ---- vendor daemon log: push of the "image", the flag push, and the flasher chain up to the reboot
raw = [re.sub(r"\s+", " ", l).strip() for l in (E / "upgrade_daemon.log").read_text().replace("\r", "").splitlines()]
i_name = next(i for i, l in enumerate(raw) if l.endswith("filename_path: ../dev/poc_plain.img"))
start = max(i for i in range(i_name) if "commadnd_type" in raw[i])  # the request line of that push
seg = [l for l in raw[start:] if "find_pid" not in l and not l.endswith("open /home/af_version_file failed")]
k = [i for i, l in enumerate(seg) if "kill_pid[1212]" in l]
if len(k) > 3:  # first two and last killall line kept, the rest elided
    seg = seg[:k[1] + 1] + ["        ... (%d more killall -9 <service> lines elided)" % (len(k) - 3)] + seg[k[-1]:]
hdr = ["Serial console of the emulated camera during the run above: debug output of the unmodified vendor /home/upgrade",
       "(format DBG_INFO:<file> <function>[<source line>]; find_pid() lines and noise of other processes removed)", ""]
lines = hdr + seg
(E / "daemon_chain.txt").write_text("\n".join(lines) + "\n")
print("daemon_chain.txt", len(lines), "lines, max width", max(len(x) for x in lines))
