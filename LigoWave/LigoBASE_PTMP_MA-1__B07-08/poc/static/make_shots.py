"""Build the five report screenshots from real evidence with tools/shot/shot.py.

    python3 -I make_shots.py <report_dir> <run_dir>
Static images come from the capstone listings produced by dis.py/lst.py (unfiltered), the
emulation images from the PoC transcript and the guest serial console of the final run.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

RD, RUN = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
IMG = RD / "image"
SPECS = RD / "_work" / "shot_specs"
IMG.mkdir(exist_ok=True)
SPECS.mkdir(parents=True, exist_ok=True)
SHOT = str(Path.home() / "FirmwareUpdateAudit/tools/shot/shot.py")
U = RD / "_work/extract/perm/1411711966/rootfs/usr/sbin/utilbox"
TOOLS = RD / "_work/tools"
PY = sys.executable


def listing(start, end):
    """Unfiltered annotated disassembly of utilbox [start, end) as display lines."""
    out = subprocess.run([PY, "-I", str(TOOLS / "lst.py"), str(U), hex(start), hex(end)],
                         stdout=subprocess.PIPE, text=True, check=True).stdout
    rows = []
    for line in out.split("\n"):
        m = re.match(r'^\s*([0-9a-f]+): ([0-9a-f]{8}) (\S+)\s*(.*?)\s*(?:; \[0x[0-9a-f]+\] = 0x[0-9a-f]+ -> (.*?))?\s*(<[A-Za-z_,]+>)?\s*$', line)
        if not m:
            continue
        addr, raw, mnem, ops, note, plt = m.groups()
        s = f"{addr}: {raw} {mnem:<7} {ops}"
        if note:
            s += f'  ; {note}'
        if plt:
            s += f"  {plt}"
        rows.append((int(addr, 16), s))
    return rows


class Pic:
    def __init__(self, name, title):
        self.name, self.title, self.lines, self.hl = name, title, [], []

    def text(self, s):
        for l in s.replace("\t", " ").split("\n"):
            self.lines.append(l)

    def asm(self, start, end, hl=()):
        base = len(self.lines)
        rows = listing(start, end)
        for i, (addr, s) in enumerate(rows):
            self.lines.append(s)
            if any(a <= addr <= b for a, b in hl):
                self.hl.append(base + i + 1)   # absolute line numbers (start_line = 1)

    def done(self):
        spec = {"output": str(IMG / self.name), "lang": "text", "start_line": 1,
                "hl_lines": sorted(set(self.hl)), "title": self.title, "code": "\n".join(self.lines)}
        (SPECS / (self.name + ".png.json")).write_text(json.dumps(spec, indent=1))
        r = subprocess.run(["python3", SHOT, str(SPECS / (self.name + ".png.json"))],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        IMG.joinpath(self.name).with_suffix(".html").unlink(missing_ok=True)
        width = max(len(l) for l in self.lines)
        print(f"{self.name}: {len(self.lines)} lines, max width {width}, hl {len(self.hl)} :: {r.stdout.strip()[-90:]}")
        assert width <= 118, self.name


clean = lambda p: re.sub(rb"\x1b\[[0-9;]*[a-zA-Z]", b"", Path(p).read_bytes().replace(b"\r", b"")).decode("utf-8", "replace")
console = clean(RUN / "console.log").split("\n")
transcript = (RUN / "poc_transcript.txt").read_text().replace("\t", " ").split("\n")
run = json.loads((RUN / "run.json").read_text())
hport = run["host_port_7777"]


def between(lines, first, last):
    a = next(i for i, l in enumerate(lines) if l.strip() == first)
    b = next(i for i, l in enumerate(lines) if i >= a and l.strip() == last)
    return [l.rstrip() for l in lines[a:b + 1]]


# 1 ------------------------------------------------------------------------------------------
p = Pic("1.png", "utilbox (factoryd) 0xfb24-0xfb8c: unauthenticated TCP/7777 client handler passes the received text to popen()")
p.text("; utilbox applet 'factoryd', TCP client handler 0xf53c: one child per connection, no credential check")
p.asm(0xF570, 0xF5F8, hl=[(0xF570, 0xF570), (0xF5B0, 0xF5B0)])
p.text("; ---- any received chunk that carries no binary magic (RTEE/WXEE/WXDA/WXEA/WCMD/WPUT/WGET/WXFA) ----")
p.asm(0xFB24, 0xFB90, hl=[(0xFB7C, 0xFB84)])
p.text("; ---- 0xff58-0xffa4: the command's stdout is read from the pipe and sent back to the TCP client ----")
p.asm(0xFF58, 0xFFA8)
p.text('; ... then pclose() at 0xff34, the 4-byte marker "$END" via send() at 0xff4c-0xff50, and back to 0xf678')
p.text(";     for the next command on the same connection (EOF -> shutdown()/close()/exit at 0xfba8-0xfbc0)")
p.done()

# 2 ------------------------------------------------------------------------------------------
p = Pic("2.png", "built-in 'upgrade' over TCP: 0xfbf8 WCMD -> control pipe -> listener 0x10a1c -> interpreter 0xf2c4 popen(\"/usr/sbin/fwupdate\")")
p.text("; (A) TCP client handler: framed command 'WCMD' | u32 len | 'upgrade'")
p.text(";     0xfc38: bl 0xb9a8 = write() of \"upgrade\\n\" into the control pipe (write end [r8+4]); child exits with 1")
p.asm(0xFBF8, 0xFBF8 + 0x20, hl=[(0xFC00, 0xFC04)])
p.asm(0xFC38, 0xFC5C, hl=[(0xFC38, 0xFC38), (0xFC54, 0xFC54)])
p.text("; (B) listener main loop: the control pipe written by the child closes the sockets and hands the")
p.text(";     text to the console interpreter 0xeec8; the listener process terminates afterwards")
p.asm(0x10A1C, 0x10A40, hl=[(0x10A34, 0x10A34)])
p.text("; (C) console interpreter 0xeec8: 'upgrade' branch (same code serves the ATAS serial console)")
p.asm(0xF2C4, 0xF2F0, hl=[(0xF2DC, 0xF2E4)])
p.done()

# 3 ------------------------------------------------------------------------------------------
p = Pic("3.png", "factoryd primitives and exposure: WPUT file write 0xfd14; launcher lines rc.sysinit:51,65-66 and calibration/start:81")
p.text("; (A) 'WPUT' | u32 | name[64] | u32 size | data  ->  arbitrary file as root:")
p.text(";     open(name, 0x242 = O_RDWR|O_CREAT|O_TRUNC, 0600) then write() of the first chunk at r4+0x4c")
p.asm(0xFD14, 0xFD6C, hl=[(0xFD18, 0xFD28), (0xFD58, 0xFD64)])
p.text("; ---- real rootfs files (line numbers from /etc/rc.d/rc.sysinit and /usr/lib/calibration/start) ----")
p.text("rc.sysinit:51:  [ -x /usr/sbin/factoryd ] && /usr/sbin/factoryd -t")
p.text("rc.sysinit:65:  #daemonized factoryd launch if ATAS enabled")
p.text("rc.sysinit:66:  [ -x /usr/sbin/factoryd ] && /usr/sbin/factoryd -t -d")
p.text("calibration/start:78:  /usr/sbin/sysconf --read product /etc/product")
p.text("calibration/start:79:  /usr/sbin/telnetd")
p.text("calibration/start:80:  /usr/sbin/dropbear -p 22 -K 0 -d /usr/lib/calibration/host-key")
p.text("calibration/start:81:  /usr/sbin/factoryd -d")
p.hl.append(len(p.lines))        # calibration/start:81  (/usr/sbin/factoryd -d)
p.text("; ---- factoryd main 0x10378-0x104f4: with '-t' (rc.sysinit) the daemon is only reached in calibration/")
p.text(";      hardware-test (execv) or ATAS mode; a provisioned device with ATAS off exits with status 1 ----")
p.asm(0x10378, 0x1038C, hl=[(0x10384, 0x10384)])
p.asm(0x104C4, 0x104F8, hl=[(0x104E8, 0x104F4)])
p.done()

# 4 ------------------------------------------------------------------------------------------
p = Pic("4_emulation.png", f"QEMU full-system emulation, PoC transcript connection 1 (hostfwd 127.0.0.1:{hport} -> guest 192.168.2.66:7777)")
p.text(f"# qemu-system-arm -M virt,highmem=off -cpu cortex-a15 (TCG), vendor userland as initramfs, Debian 6.1 armmp kernel")
i1 = next(i for i, l in enumerate(transcript) if l.startswith("$ nc") and "connection 1" in l)
i2 = next(i for i, l in enumerate(transcript) if l.startswith("$ nc") and "connection 2" in l)
for l in transcript[i1:i2]:
    if l.strip():
        p.lines.append(l.rstrip())
L = p.lines
for i, l in enumerate(L):
    if ("<<< uid=0" in l or "<<< shell=" in l or "<<< 0cd9ff6d" in l or "Unsupported image" in l
            or "<<< -rw-------    1 admin    root          2040 Dec 28 22:08 .fwupdate.bin" in l
            or l.startswith(">>> id") or l.startswith(">>> /usr/sbin/fwupdate") or l.startswith(">>> WPUT frame (A)")):
        p.hl.append(i + 1)
p.done()

# 5 ------------------------------------------------------------------------------------------
p = Pic("5_emulation.png", "QEMU full-system emulation: built-in 'upgrade' (connection 2) and the guest-side state captured on the serial console")
vend = between(console, "== LAB NET vendor ==", "== LAB ENDNET vendor ==")
procs = between(console, "== LAB: factoryd processes (vendor-started) ==", "== LAB READY ==")
after = between(console, "== LAB POC GUEST STATE ==", "== LAB END POC ==")
p.text("# guest serial console before the PoC (vendor boot, calibration mode because licence/config are absent):")
for l in vend[1:]:
    if ":7777" in l:
        p.lines.append(l.rstrip())
for l in procs[1:]:
    if l.startswith("pid=179"):
        p.lines.append(l.rstrip())
p.hl += [2, 3, 5, 6]                # both 7777 listeners, exe = utilbox, uid 0
for l in transcript[i2:]:
    if l.strip():
        p.lines.append(l.rstrip())
p.hl.append(len(p.lines))           # "recv() after $END: EOF"
p.text("")
p.text("# guest serial console after the PoC:")
for l in after[1:]:
    if l.startswith("--- dmesg"):
        break
    if l.strip():
        p.lines.append(l.rstrip())
        if l.startswith("765"):
            p.text("# (only the second, non-listening 'factoryd -d' instance is left; listener pid 179 is gone)")
L = p.lines
for i, l in enumerate(L):
    if ("9729c3d52f52c105efcfaec64c447f5e  /tmp/.fwupdate.bin" in l
            or l.startswith("netstat-grep rc=1")
            or l.startswith("-rw-------    1 admin    root          2040 Dec 28 22:08 .fwupdate.bin")):
        p.hl.append(i + 1)
p.text("# [note] 9729c3d5... is the md5 of the stage-B payload that the PoC sent in its WPUT frame")
p.done()
